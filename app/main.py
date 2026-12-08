import json
from fastapi import FastAPI, HTTPException
from app.db import init_db, connection
from app.schemas import RunRequest, ReviewRequest
from app.agent import start_run, review_action
from app.audit import now
app=FastAPI(title="Business Operations AI Agent",version="1.0.0",description="Week 8 Day 4 capstone")
@app.on_event("startup")
def startup(): init_db()
@app.get("/health")
def health(): return {"status":"ok"}
@app.post("/runs")
def create_run(req:RunRequest): return start_run(req.goal)
@app.get("/runs")
def list_runs():
    with connection() as (conn,kind):
        if kind=="postgres":
            with conn.cursor() as cur: cur.execute("SELECT id,goal,status,created_at,updated_at,total_tokens FROM runs ORDER BY created_at DESC"); rows=cur.fetchall()
            return [{"id":r[0],"goal":r[1],"status":r[2],"created_at":r[3],"updated_at":r[4],"total_tokens":r[5]} for r in rows]
        return [dict(r) for r in conn.execute("SELECT id,goal,status,created_at,updated_at,total_tokens FROM runs ORDER BY created_at DESC").fetchall()]
@app.get("/runs/{run_id}")
def get_run(run_id:str):
    with connection() as (conn,kind):
        if kind=="postgres":
            with conn.cursor() as cur:
                cur.execute("SELECT id,goal,status,state_json,created_at,updated_at,total_tokens FROM runs WHERE id=%s",(run_id,)); run=cur.fetchone()
                if not run: raise HTTPException(404,"Run not found")
                cur.execute("SELECT step_no,timestamp,thought,action,input_json,observation,tokens,status FROM agent_steps WHERE run_id=%s ORDER BY step_no",(run_id,)); steps=cur.fetchall()
                cur.execute("SELECT id,tool_name,status,reviewer,reviewed_at,decision_reason FROM pending_actions WHERE run_id=%s",(run_id,)); pending=cur.fetchall()
                cur.execute("SELECT reviewer,decision,reason,timestamp FROM approvals WHERE run_id=%s",(run_id,)); approvals=cur.fetchall()
        else:
            run=conn.execute("SELECT id,goal,status,state_json,created_at,updated_at,total_tokens FROM runs WHERE id=?",(run_id,)).fetchone()
            if not run: raise HTTPException(404,"Run not found")
            steps=conn.execute("SELECT step_no,timestamp,thought,action,input_json,observation,tokens,status FROM agent_steps WHERE run_id=? ORDER BY step_no",(run_id,)).fetchall()
            pending=conn.execute("SELECT id,tool_name,status,reviewer,reviewed_at,decision_reason FROM pending_actions WHERE run_id=?",(run_id,)).fetchall()
            approvals=conn.execute("SELECT reviewer,decision,reason,timestamp FROM approvals WHERE run_id=?",(run_id,)).fetchall()
    def rowdict(r,keys): return dict(r) if hasattr(r,"keys") else dict(zip(keys,r))
    return {"run":{"id":run[0],"goal":run[1],"status":run[2],"state":json.loads(run[3]),"created_at":run[4],"updated_at":run[5],"total_tokens":run[6]},"steps":[rowdict(r,["step_no","timestamp","thought","action","input_json","observation","tokens","status"]) for r in steps],"pending_actions":[rowdict(r,["id","tool_name","status","reviewer","reviewed_at","decision_reason"]) for r in pending],"approvals":[rowdict(r,["reviewer","decision","reason","timestamp"]) for r in approvals]}
@app.post("/actions/{action_id}/approve")
def approve(action_id:str,req:ReviewRequest):
    result=review_action(action_id,True,req.reviewer,req.reason)
    if result is None: raise HTTPException(404,"Pending action not found")
    return result
@app.post("/actions/{action_id}/reject")
def reject(action_id:str,req:ReviewRequest):
    result=review_action(action_id,False,req.reviewer,req.reason)
    if result is None: raise HTTPException(404,"Pending action not found")
    return result
