import json, uuid
from app.db import connection
from app.audit import now, log_step, log_guard
from app.security import input_guard, output_guard, redact
from app.config import MAX_ITERATIONS, TOKEN_BUDGET
from app.planner import plan_goal
from tools.registry import TOOLS

def _save_run(run_id, goal, status, state, tokens):
    stamp=now(); payload=json.dumps(state)
    with connection() as (conn,kind):
        if kind=="postgres":
            with conn.cursor() as cur:
                cur.execute("INSERT INTO runs(id,goal,status,state_json,created_at,updated_at,total_tokens) VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET status=EXCLUDED.status,state_json=EXCLUDED.state_json,updated_at=EXCLUDED.updated_at,total_tokens=EXCLUDED.total_tokens",(run_id,redact(goal),status,payload,stamp,stamp,tokens))
        else:
            conn.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET status=excluded.status,state_json=excluded.state_json,updated_at=excluded.updated_at,total_tokens=excluded.total_tokens",(run_id,redact(goal),status,payload,stamp,stamp,tokens)); conn.commit()

def _pending(run_id, item, state):
    aid=str(uuid.uuid4()); stamp=now()
    with connection() as (conn,kind):
        vals=(aid,run_id,item["tool"],json.dumps(item["arguments"]),json.dumps(state),"pending",stamp)
        if kind=="postgres":
            with conn.cursor() as cur: cur.execute("INSERT INTO pending_actions(id,run_id,tool_name,arguments_json,state_json,status,created_at) VALUES(%s,%s,%s,%s,%s,%s,%s)",vals)
        else: conn.execute("INSERT INTO pending_actions(id,run_id,tool_name,arguments_json,state_json,status,created_at) VALUES(?,?,?,?,?,?,?)",vals); conn.commit()
    return aid

def start_run(goal):
    ok,reason=input_guard(goal); run_id=str(uuid.uuid4())
    log_guard(run_id,"input","allow" if ok else "block",reason)
    state={"plan":plan_goal(goal) if ok else [],"next_index":0,"results":[],"goal":goal,"steps":0}
    _save_run(run_id,goal,"running" if ok else "blocked",state,0)
    if not ok: return {"run_id":run_id,"status":"blocked","message":reason}
    return _continue(run_id,state,0)

def _continue(run_id,state,tokens):
    plan=state["plan"]
    while state["next_index"] < len(plan) and state["steps"] < MAX_ITERATIONS and tokens < TOKEN_BUDGET:
        item=plan[state["next_index"]]; tool=TOOLS[item["tool"]]; step=state["steps"]+1
        if tool.approval_required:
            aid=_pending(run_id,item,state)
            log_step(run_id,step,"Action requires human approval",item["tool"],item["arguments"],f"Paused; pending action {aid}",0,"awaiting_approval")
            _save_run(run_id,state["goal"],"paused",state,tokens)
            return {"run_id":run_id,"status":"paused","pending_action_id":aid,"pending_tool":item["tool"],"results":state["results"],"total_tokens":tokens}
        try:
            result=tool.function(**item["arguments"]); ok,why=output_guard(result)
            log_guard(run_id,"output","allow" if ok else "block",why)
            if not ok: result={"status":"blocked","reason":why}
            result_text=json.dumps(result,default=str)
            tokens += max(1,len(json.dumps(item["arguments"]))//4 + len(result_text)//4)
            state["results"].append({"tool":item["tool"],"result":result})
            log_step(run_id,step,"Execute planned business operation",item["tool"],item["arguments"],result_text,max(1,len(result_text)//4),"success" if ok else "blocked")
        except Exception as exc:
            log_step(run_id,step,"Tool execution failed",item["tool"],item["arguments"],str(exc),0,"error")
            state["results"].append({"tool":item["tool"],"error":str(exc)})
        state["steps"]+=1; state["next_index"]+=1
    status="completed" if state["next_index"]>=len(plan) else "limit_reached"
    _save_run(run_id,state["goal"],status,state,tokens)
    return {"run_id":run_id,"status":status,"results":state["results"],"steps":state["steps"],"total_tokens":tokens}

def review_action(action_id, approve, reviewer, reason=""):
    with connection() as (conn,kind):
        q="SELECT run_id,tool_name,arguments_json,state_json,status FROM pending_actions WHERE id="+("%s" if kind=="postgres" else "?")
        if kind=="postgres":
            with conn.cursor() as cur: cur.execute(q,(action_id,)); row=cur.fetchone()
        else: row=conn.execute(q,(action_id,)).fetchone()
        if not row: return None
        run_id,tool_name,args_json,state_json,status=row
        if status!="pending": return {"status":"already_reviewed","action_id":action_id}
        state=json.loads(state_json); args=json.loads(args_json)
        decision="approved" if approve else "rejected"; stamp=now()
        if kind=="postgres":
            with conn.cursor() as cur:
                cur.execute("UPDATE pending_actions SET status=%s,reviewer=%s,reviewed_at=%s,decision_reason=%s WHERE id=%s",(decision,reviewer,stamp,redact(reason),action_id))
                cur.execute("INSERT INTO approvals(action_id,run_id,reviewer,decision,reason,timestamp) VALUES(%s,%s,%s,%s,%s,%s)",(action_id,run_id,redact(reviewer),decision,redact(reason),stamp))
        else:
            conn.execute("UPDATE pending_actions SET status=?,reviewer=?,reviewed_at=?,decision_reason=? WHERE id=?",(decision,reviewer,stamp,redact(reason),action_id))
            conn.execute("INSERT INTO approvals(action_id,run_id,reviewer,decision,reason,timestamp) VALUES(?,?,?,?,?,?)",(action_id,run_id,redact(reviewer),decision,redact(reason),stamp)); conn.commit()
    from app.audit import log_step
    log_step(run_id,state["steps"]+1,f"Reviewer {decision}: {reason}",tool_name,args,f"Action {decision} by {reviewer}",0,decision)
    if approve:
        result=TOOLS[tool_name].function(**args)
        state["results"].append({"tool":tool_name,"result":result,"approved_by":reviewer})
    else:
        state["results"].append({"tool":tool_name,"result":{"status":"rejected","reason":reason or "Rejected by reviewer"},"reviewed_by":reviewer})
    state["steps"]+=1; state["next_index"]+=1
    return _continue(run_id,state,0)
