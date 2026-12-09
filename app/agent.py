
import json
import uuid

from app.db import connection
from app.audit import now, log_step, log_guard
from app.security import input_guard, output_guard, redact
from app.config import MAX_ITERATIONS, TOKEN_BUDGET
from app.planner import plan_goal
from tools.registry import TOOLS


def _estimate_tokens(arguments, result):
    """Estimate tokens using the existing text-length approach."""
    args_text = json.dumps(arguments, default=str)
    result_text = json.dumps(result, default=str)
    return max(1, len(args_text) // 4 + len(result_text) // 4)


def _save_run(run_id, goal, status, state, tokens):
    stamp = now()
    state["total_tokens"] = tokens
    payload = json.dumps(state, default=str)

    with connection() as (conn, kind):
        if kind == "postgres":
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO runs
                    (id, goal, status, state_json, created_at,
                     updated_at, total_tokens)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT(id) DO UPDATE SET
                        status = EXCLUDED.status,
                        state_json = EXCLUDED.state_json,
                        updated_at = EXCLUDED.updated_at,
                        total_tokens = EXCLUDED.total_tokens
                    """,
                    (
                        run_id,
                        redact(goal),
                        status,
                        payload,
                        stamp,
                        stamp,
                        tokens
                    )
                )
        else:
            conn.execute(
                """
                INSERT INTO runs
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at,
                    total_tokens = excluded.total_tokens
                """,
                (
                    run_id,
                    redact(goal),
                    status,
                    payload,
                    stamp,
                    stamp,
                    tokens
                )
            )
            conn.commit()


def _pending(run_id, item, state):
    """Save an action waiting for human approval."""

    action_id = str(uuid.uuid4())
    stamp = now()

    with connection() as (conn, kind):
        values = (
            action_id,
            run_id,
            item["tool"],
            json.dumps(item["arguments"], default=str),
            json.dumps(state, default=str),
            "pending",
            stamp
        )

        if kind == "postgres":
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO pending_actions
                    (id, run_id, tool_name, arguments_json,
                     state_json, status, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    values
                )
        else:
            conn.execute(
                """
                INSERT INTO pending_actions
                (id, run_id, tool_name, arguments_json,
                 state_json, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                values
            )
            conn.commit()

    return action_id


def prepare_run(goal):
    """
    Validate the goal, generate the plan and save the run.

    Returns:
        response: API response information
        state: Agent state for execution, or None if blocked
    """

    run_id = str(uuid.uuid4())

    ok, reason = input_guard(goal)

    log_guard(
        run_id,
        "input",
        "allow" if ok else "block",
        reason
    )

    if not ok:
        state = {
            "plan": [],
            "next_index": 0,
            "results": [],
            "goal": goal,
            "steps": 0,
            "total_tokens": 0
        }

        _save_run(
            run_id,
            goal,
            "blocked",
            state,
            0
        )

        return {
            "run_id": run_id,
            "status": "blocked",
            "message": reason
        }, None

    try:
        plan = plan_goal(goal)

        if plan is None:
            plan = []

        state = {
            "plan": plan,
            "next_index": 0,
            "results": [],
            "goal": goal,
            "steps": 0,
            "total_tokens": 0
        }

        _save_run(
            run_id,
            goal,
            "running",
            state,
            0
        )

        return {
            "run_id": run_id,
            "status": "running"
        }, state

    except Exception as exc:
        state = {
            "plan": [],
            "next_index": 0,
            "results": [],
            "goal": goal,
            "steps": 0,
            "total_tokens": 0,
            "error": redact(str(exc))
        }

        _save_run(
            run_id,
            goal,
            "failed",
            state,
            0
        )

        return {
            "run_id": run_id,
            "status": "failed",
            "message": "Unable to create the execution plan."
        }, None


def execute_prepared_run(run_id, state):
    """Execute a prepared run as a background task."""

    tokens = int(state.get("total_tokens", 0))

    try:
        return _continue(run_id, state, tokens)

    except Exception as exc:
        error_message = redact(str(exc))

        try:
            log_step(
                run_id,
                state.get("steps", 0) + 1,
                "Agent execution failed",
                "system",
                {},
                error_message,
                0,
                "error"
            )
        except Exception:
            pass

        state["error"] = error_message

        _save_run(
            run_id,
            state["goal"],
            "failed",
            state,
            tokens
        )

        return {
            "run_id": run_id,
            "status": "failed",
            "message": "Agent execution failed."
        }


def start_run(goal):
    """
    Original synchronous interface.
    Kept for compatibility with run_demo.py and existing tests.
    """

    response, state = prepare_run(goal)

    if state is None:
        return response

    return execute_prepared_run(
        response["run_id"],
        state
    )


def _continue(run_id, state, tokens):
    """Execute the remaining steps of the agent plan."""

    plan = state["plan"]

    while (
        state["next_index"] < len(plan)
        and state["steps"] < MAX_ITERATIONS
        and tokens < TOKEN_BUDGET
    ):
        state["total_tokens"] = tokens

        item = plan[state["next_index"]]
        tool_name = item["tool"]
        arguments = item["arguments"]

        if tool_name not in TOOLS:
            raise ValueError(f"Unknown tool: {tool_name}")

        tool = TOOLS[tool_name]
        step = state["steps"] + 1

        # Human approval is required.
        if tool.approval_required:
            action_id = _pending(run_id, item, state)

            log_step(
                run_id,
                step,
                "Action requires human approval",
                tool_name,
                arguments,
                f"Paused; pending action {action_id}",
                0,
                "awaiting_approval"
            )

            _save_run(
                run_id,
                state["goal"],
                "paused",
                state,
                tokens
            )

            return {
                "run_id": run_id,
                "status": "paused",
                "pending_action_id": action_id,
                "pending_tool": tool_name,
                "results": state["results"],
                "total_tokens": tokens
            }

        try:
            result = tool.function(**arguments)

            ok, reason = output_guard(result)

            log_guard(
                run_id,
                "output",
                "allow" if ok else "block",
                reason
            )

            if not ok:
                result = {
                    "status": "blocked",
                    "reason": reason
                }

            result_text = json.dumps(
                result,
                default=str
            )

            used_tokens = max(
                1,
                len(json.dumps(arguments, default=str)) // 4
                + len(result_text) // 4
            )

            tokens += used_tokens

            state["results"].append({
                "tool": tool_name,
                "result": result
            })

            log_step(
                run_id,
                step,
                "Execute planned business operation",
                tool_name,
                arguments,
                result_text,
                max(1, len(result_text) // 4),
                "success" if ok else "blocked"
            )

        except Exception as exc:
            error_message = redact(str(exc))

            log_step(
                run_id,
                step,
                "Tool execution failed",
                tool_name,
                arguments,
                error_message,
                0,
                "error"
            )

            state["results"].append({
                "tool": tool_name,
                "error": error_message
            })

        state["steps"] += 1
        state["next_index"] += 1
        state["total_tokens"] = tokens

        # Save after every step for live UI polling.
        _save_run(
            run_id,
            state["goal"],
            "running",
            state,
            tokens
        )

    if state["next_index"] >= len(plan):
        final_status = "completed"
    else:
        final_status = "limit_reached"

    state["total_tokens"] = tokens

    _save_run(
        run_id,
        state["goal"],
        final_status,
        state,
        tokens
    )

    return {
        "run_id": run_id,
        "status": final_status,
        "results": state["results"],
        "steps": state["steps"],
        "total_tokens": tokens
    }


def review_action(action_id, approve, reviewer, reason=""):
    """Approve or reject a pending action."""

    with connection() as (conn, kind):

        query = (
            "SELECT run_id, tool_name, arguments_json, "
            "state_json, status FROM pending_actions WHERE id = "
            + ("%s" if kind == "postgres" else "?")
        )

        if kind == "postgres":
            with conn.cursor() as cur:
                cur.execute(query, (action_id,))
                row = cur.fetchone()
        else:
            row = conn.execute(
                query,
                (action_id,)
            ).fetchone()

        if not row:
            return None

        run_id = row[0]
        tool_name = row[1]
        arguments_json = row[2]
        state_json = row[3]
        current_status = row[4]

        if current_status != "pending":
            return {
                "status": "already_reviewed",
                "action_id": action_id
            }

        state = json.loads(state_json)
        arguments = json.loads(arguments_json)

        decision = "approved" if approve else "rejected"
        stamp = now()

        if kind == "postgres":
            with conn.cursor() as cur:

                cur.execute(
                    """
                    UPDATE pending_actions
                    SET status = %s,
                        reviewer = %s,
                        reviewed_at = %s,
                        decision_reason = %s
                    WHERE id = %s AND status = 'pending'
                    """,
                    (
                        decision,
                        redact(reviewer),
                        stamp,
                        redact(reason),
                        action_id
                    )
                )

                cur.execute(
                    """
                    INSERT INTO approvals
                    (action_id, run_id, reviewer, decision,
                     reason, timestamp)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        action_id,
                        run_id,
                        redact(reviewer),
                        decision,
                        redact(reason),
                        stamp
                    )
                )

        else:
            cursor = conn.execute(
                """
                UPDATE pending_actions
                SET status = ?,
                    reviewer = ?,
                    reviewed_at = ?,
                    decision_reason = ?
                WHERE id = ? AND status = 'pending'
                """,
                (
                    decision,
                    redact(reviewer),
                    stamp,
                    redact(reason),
                    action_id
                )
            )

            if cursor.rowcount == 0:
                conn.rollback()
                return {
                    "status": "already_reviewed",
                    "action_id": action_id
                }

            conn.execute(
                """
                INSERT INTO approvals
                (action_id, run_id, reviewer, decision,
                 reason, timestamp)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    action_id,
                    run_id,
                    redact(reviewer),
                    decision,
                    redact(reason),
                    stamp
                )
            )

            conn.commit()

    step = state.get("steps", 0) + 1

    log_step(
        run_id,
        step,
        f"Reviewer {decision}: {redact(reason)}",
        tool_name,
        arguments,
        f"Action {decision} by {redact(reviewer)}",
        0,
        decision
    )

    tokens = int(state.get("total_tokens", 0))

    if approve:
        if tool_name not in TOOLS:
            raise ValueError(f"Unknown tool: {tool_name}")

        if tokens >= TOKEN_BUDGET:
            result = {
                "status": "blocked",
                "reason": "Token budget exceeded"
            }
            execution_status = "blocked"

        else:
            try:
                tool = TOOLS[tool_name]
                result = tool.function(**arguments)

                ok, output_reason = output_guard(result)

                log_guard(
                    run_id,
                    "output",
                    "allow" if ok else "block",
                    output_reason
                )

                if not ok:
                    result = {
                        "status": "blocked",
                        "reason": output_reason
                    }
                    execution_status = "blocked"
                else:
                    tokens += _estimate_tokens(arguments, result)
                    execution_status = "success"

            except Exception as exc:
                result = {
                    "status": "error",
                    "reason": redact(str(exc))
                }
                execution_status = "error"

        state["results"].append({
            "tool": tool_name,
            "result": result,
            "approved_by": redact(reviewer)
        })

        if execution_status in ("blocked", "error"):
            log_step(
                run_id,
                step,
                "Approved action did not execute successfully",
                tool_name,
                arguments,
                json.dumps(result, default=str),
                0,
                execution_status
            )

    else:
        result = {
            "status": "rejected",
            "reason": redact(reason) if reason else "Rejected by reviewer"
        }

        state["results"].append({
            "tool": tool_name,
            "result": result,
            "reviewed_by": redact(reviewer)
        })

    state["steps"] += 1
    state["next_index"] += 1
    state["total_tokens"] = tokens

    _save_run(
        run_id,
        state["goal"],
        "running",
        state,
        tokens
    )

    return _continue(
        run_id,
        state,
        tokens
    )
