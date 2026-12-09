
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.db import init_db, connection
from app.schemas import RunRequest, ReviewRequest
from app.agent import (
    start_run,
    review_action,
    prepare_run,
    execute_prepared_run
)


app = FastAPI(
    title="NOVA - Business Operations AI Agent",
    version="1.1.0",
    description="Week 8 AI Agent Capstone - NOVA Command Center"
)


# --------------------------------------------------
# FRONTEND CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app.mount(
    "/static",
    StaticFiles(directory=str(FRONTEND_DIR)),
    name="static"
)


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(FRONTEND_DIR / "index.html")


# --------------------------------------------------
# DATABASE INITIALIZATION
# --------------------------------------------------

@app.on_event("startup")
def startup():
    init_db()


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.get("/health")
def health():
    return {"status": "ok"}


# --------------------------------------------------
# ORIGINAL RUN ENDPOINT
# --------------------------------------------------

@app.post("/runs")
def create_run(req: RunRequest):
    return start_run(req.goal)


# --------------------------------------------------
# DASHBOARD BACKGROUND RUN ENDPOINT
# --------------------------------------------------

@app.post("/ui/runs")
def create_ui_run(
    req: RunRequest,
    background_tasks: BackgroundTasks
):
    response, state = prepare_run(req.goal)

    if state is not None:
        background_tasks.add_task(
            execute_prepared_run,
            response["run_id"],
            state
        )

    return response


# --------------------------------------------------
# LIST ALL RUNS
# --------------------------------------------------

@app.get("/runs")
def list_runs():

    with connection() as (conn, kind):

        if kind == "postgres":

            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, goal, status, created_at,
                           updated_at, total_tokens
                    FROM runs
                    ORDER BY created_at DESC
                    """
                )

                rows = cur.fetchall()

            return [
                {
                    "id": r[0],
                    "goal": r[1],
                    "status": r[2],
                    "created_at": r[3],
                    "updated_at": r[4],
                    "total_tokens": r[5]
                }
                for r in rows
            ]

        rows = conn.execute(
            """
            SELECT id, goal, status, created_at,
                   updated_at, total_tokens
            FROM runs
            ORDER BY created_at DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]


# --------------------------------------------------
# GET COMPLETE RUN DETAILS
# --------------------------------------------------

@app.get("/runs/{run_id}")
def get_run(run_id: str):

    with connection() as (conn, kind):

        if kind == "postgres":

            with conn.cursor() as cur:

                cur.execute(
                    """
                    SELECT id, goal, status, state_json,
                           created_at, updated_at, total_tokens
                    FROM runs
                    WHERE id = %s
                    """,
                    (run_id,)
                )

                run = cur.fetchone()

                if not run:
                    raise HTTPException(
                        status_code=404,
                        detail="Run not found"
                    )

                cur.execute(
                    """
                    SELECT step_no, timestamp, thought, action,
                           input_json, observation, tokens, status
                    FROM agent_steps
                    WHERE run_id = %s
                    ORDER BY step_no
                    """,
                    (run_id,)
                )

                steps = cur.fetchall()

                cur.execute(
                    """
                    SELECT id, tool_name, status, reviewer,
                           reviewed_at, decision_reason
                    FROM pending_actions
                    WHERE run_id = %s
                    ORDER BY created_at
                    """,
                    (run_id,)
                )

                pending = cur.fetchall()

                cur.execute(
                    """
                    SELECT reviewer, decision, reason, timestamp
                    FROM approvals
                    WHERE run_id = %s
                    """,
                    (run_id,)
                )

                approvals = cur.fetchall()

        else:

            run = conn.execute(
                """
                SELECT id, goal, status, state_json,
                       created_at, updated_at, total_tokens
                FROM runs
                WHERE id = ?
                """,
                (run_id,)
            ).fetchone()

            if not run:
                raise HTTPException(
                    status_code=404,
                    detail="Run not found"
                )

            steps = conn.execute(
                """
                SELECT step_no, timestamp, thought, action,
                       input_json, observation, tokens, status
                FROM agent_steps
                WHERE run_id = ?
                ORDER BY step_no
                """,
                (run_id,)
            ).fetchall()

            pending = conn.execute(
                """
                SELECT id, tool_name, status, reviewer,
                       reviewed_at, decision_reason
                FROM pending_actions
                WHERE run_id = ?
                ORDER BY created_at
                """,
                (run_id,)
            ).fetchall()

            approvals = conn.execute(
                """
                SELECT reviewer, decision, reason, timestamp
                FROM approvals
                WHERE run_id = ?
                """,
                (run_id,)
            ).fetchall()

    def rowdict(row, keys):
        if hasattr(row, "keys"):
            return dict(row)
        return dict(zip(keys, row))

    return {
        "run": {
            "id": run[0],
            "goal": run[1],
            "status": run[2],
            "state": json.loads(run[3]),
            "created_at": run[4],
            "updated_at": run[5],
            "total_tokens": run[6]
        },

        "steps": [
            rowdict(
                r,
                [
                    "step_no",
                    "timestamp",
                    "thought",
                    "action",
                    "input_json",
                    "observation",
                    "tokens",
                    "status"
                ]
            )
            for r in steps
        ],

        "pending_actions": [
            rowdict(
                r,
                [
                    "id",
                    "tool_name",
                    "status",
                    "reviewer",
                    "reviewed_at",
                    "decision_reason"
                ]
            )
            for r in pending
        ],

        "approvals": [
            rowdict(
                r,
                [
                    "reviewer",
                    "decision",
                    "reason",
                    "timestamp"
                ]
            )
            for r in approvals
        ]
    }


# --------------------------------------------------
# AUDIT TRAIL REPLAY (READ-ONLY)
# --------------------------------------------------

@app.get("/runs/{run_id}/replay")
def replay_run(run_id: str):
    """Return historical run events without executing tools."""

    def as_dict(row, keys):
        if hasattr(row, "keys"):
            return dict(row)
        return dict(zip(keys, row))

    with connection() as (conn, kind):

        if kind == "postgres":
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, goal, status, created_at,
                           updated_at, total_tokens
                    FROM runs WHERE id = %s
                    """,
                    (run_id,)
                )
                run = cur.fetchone()

                if not run:
                    raise HTTPException(
                        status_code=404,
                        detail="Run not found"
                    )

                cur.execute(
                    """
                    SELECT step_no, timestamp, thought, action,
                           input_json, observation, tokens, status
                    FROM agent_steps
                    WHERE run_id = %s
                    ORDER BY step_no
                    """,
                    (run_id,)
                )
                steps = cur.fetchall()

                cur.execute(
                    """
                    SELECT timestamp, guard_type, decision, reason
                    FROM guard_events
                    WHERE run_id = %s
                    """,
                    (run_id,)
                )
                guards = cur.fetchall()

                cur.execute(
                    """
                    SELECT reviewer, decision, reason, timestamp
                    FROM approvals
                    WHERE run_id = %s
                    """,
                    (run_id,)
                )
                approvals = cur.fetchall()

                cur.execute(
                    """
                    SELECT id, tool_name, status, reviewer,
                           created_at, reviewed_at, decision_reason
                    FROM pending_actions
                    WHERE run_id = %s
                    """,
                    (run_id,)
                )
                pending = cur.fetchall()

        else:
            run = conn.execute(
                """
                SELECT id, goal, status, created_at,
                       updated_at, total_tokens
                FROM runs WHERE id = ?
                """,
                (run_id,)
            ).fetchone()

            if not run:
                raise HTTPException(
                    status_code=404,
                    detail="Run not found"
                )

            steps = conn.execute(
                """
                SELECT step_no, timestamp, thought, action,
                       input_json, observation, tokens, status
                FROM agent_steps
                WHERE run_id = ?
                ORDER BY step_no
                """,
                (run_id,)
            ).fetchall()

            guards = conn.execute(
                """
                SELECT timestamp, guard_type, decision, reason
                FROM guard_events
                WHERE run_id = ?
                """,
                (run_id,)
            ).fetchall()

            approvals = conn.execute(
                """
                SELECT reviewer, decision, reason, timestamp
                FROM approvals
                WHERE run_id = ?
                """,
                (run_id,)
            ).fetchall()

            pending = conn.execute(
                """
                SELECT id, tool_name, status, reviewer,
                       created_at, reviewed_at, decision_reason
                FROM pending_actions
                WHERE run_id = ?
                """,
                (run_id,)
            ).fetchall()

    run_data = as_dict(
        run,
        ["id", "goal", "status", "created_at",
         "updated_at", "total_tokens"]
    )

    timeline = []

    for row in steps:
        item = as_dict(
            row,
            ["step_no", "timestamp", "thought", "action",
             "input_json", "observation", "tokens", "status"]
        )

        try:
            item["inputs"] = json.loads(item["input_json"] or "{}")
        except (ValueError, TypeError):
            item["inputs"] = {}

        item.pop("input_json", None)
        item["event_type"] = "tool_step"
        timeline.append(item)

    for row in guards:
        item = as_dict(
            row,
            ["timestamp", "guard_type", "decision", "reason"]
        )
        item["event_type"] = "security_guard"
        timeline.append(item)

    for row in approvals:
        item = as_dict(
            row,
            ["reviewer", "decision", "reason", "timestamp"]
        )
        item["event_type"] = "approval"
        timeline.append(item)

    for row in pending:
        item = as_dict(
            row,
            ["id", "tool_name", "status", "reviewer",
             "created_at", "reviewed_at", "decision_reason"]
        )
        item["event_type"] = "approval_request"
        item["timestamp"] = item["created_at"]
        timeline.append(item)

    timeline.sort(
        key=lambda event: (
            str(event.get("timestamp") or ""),
            event["event_type"]
        )
    )

    return {
        "run": run_data,
        "timeline": timeline,
        "event_count": len(timeline),
        "replay_mode": "read_only"
    }

# --------------------------------------------------
# APPROVE ACTION
# --------------------------------------------------

@app.post("/actions/{action_id}/approve")
def approve(action_id: str, req: ReviewRequest):

    result = review_action(
        action_id,
        True,
        req.reviewer,
        req.reason
    )

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Pending action not found"
        )

    return result


# --------------------------------------------------
# REJECT ACTION
# --------------------------------------------------

@app.post("/actions/{action_id}/reject")
def reject(action_id: str, req: ReviewRequest):

    result = review_action(
        action_id,
        False,
        req.reviewer,
        req.reason
    )

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Pending action not found"
        )

    return result
