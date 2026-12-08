"""Small deterministic planner so the capstone runs without an LLM API key.
For production, replace plan_goal with an LLM planner that returns the same list format.
"""
def plan_goal(goal: str):
    g=goal.lower(); plan=[]
    if "sales" in g and any(term in g for term in ["summarise", "summarize", "summary", "total", "by region", "sales in", "revenue"]):
        month=next((m for m in ["January","February","March","April","May","June","July","August","September","October","November","December"] if m.lower() in g),"March")
        plan.append({"tool":"query_sales_db","arguments":{"month":month}})
    if any(x in g for x in ["leave","policy","expense","remote"]):
        q="leave policy" if "leave" in g else ("expense policy" if "expense" in g else "remote work policy")
        plan.append({"tool":"search_knowledge_base","arguments":{"query":q}})
    if "rate" in g or "currency" in g or "usd/inr" in g:
        plan.append({"tool":"fetch_live_data","arguments":{"base":"USD","target":"INR"}})
    if "draft" in g or "email" in g:
        plan.append({"tool":"draft_email","arguments":{"to":"sales-head@example.com","subject":"Business operations update","body":"Please review the latest business operations summary."}})
    if "crm" in g or "customer" in g:
        plan.append({"tool":"update_crm","arguments":{"customer_id":1,"status":"contacted","notes":"Follow-up requested by operations agent."}})
    if not plan:
        plan.append({"tool":"search_knowledge_base","arguments":{"query":goal}})
    plan.append({"tool":"generate_report","arguments":{"title":"Business Operations Summary","items":[f"Completed requested task: {goal}"]}})
    return plan
