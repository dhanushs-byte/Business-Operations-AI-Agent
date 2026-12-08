import json
from datetime import datetime, timezone
from app.db import connection
from app.security import redact

def now(): return datetime.now(timezone.utc).isoformat()
def _insert(sql, vals):
    with connection() as (conn, kind):
        q = sql.replace("?", "%s") if kind == "postgres" else sql
        if kind == "postgres":
            with conn.cursor() as cur: cur.execute(q, vals)
        else: conn.execute(q, vals); conn.commit()

def log_step(run_id, step_no, thought, action, inputs, observation, tokens, status):
    _insert("INSERT INTO agent_steps(run_id,step_no,timestamp,thought,action,input_json,observation,tokens,status) VALUES(?,?,?,?,?,?,?,?,?)",
      (run_id,step_no,now(),redact(thought),redact(action),redact(json.dumps(inputs, default=str)),redact(observation),tokens,status))
def log_guard(run_id, guard_type, decision, reason):
    _insert("INSERT INTO guard_events(run_id,timestamp,guard_type,decision,reason) VALUES(?,?,?,?,?)",(run_id,now(),guard_type,decision,redact(reason)))
def log_approval(action_id, run_id, reviewer, decision, reason):
    _insert("INSERT INTO approvals(action_id,run_id,reviewer,decision,reason,timestamp) VALUES(?,?,?,?,?,?)",(action_id,run_id,redact(reviewer),decision,redact(reason),now()))
