from dataclasses import dataclass
from typing import Callable
from tools.business_tools import query_sales_db, search_knowledge_base, draft_email, update_crm, generate_report, fetch_live_data
@dataclass
class Tool:
    name: str
    description: str
    risk: str
    schema: dict
    function: Callable
    approval_required: bool = False
TOOLS = {
 "query_sales_db": Tool("query_sales_db","Read sales totals using allowlisted month/region filters; never accepts SQL.","low",{"type":"object","properties":{"month":{"type":"string"},"region":{"type":"string"}},"required":["month"]},query_sales_db),
 "search_knowledge_base": Tool("search_knowledge_base","Search the local company policy knowledge base.","low",{"type":"object","properties":{"query":{"type":"string"}},"required":["query"]},search_knowledge_base),
 "draft_email": Tool("draft_email","Create an email draft; sending requires human approval.","high",{"type":"object","properties":{"to":{"type":"string"},"subject":{"type":"string"},"body":{"type":"string"}},"required":["to","subject","body"]},draft_email,True),
 "update_crm": Tool("update_crm","Update a CRM customer status/notes; write requires human approval.","high",{"type":"object","properties":{"customer_id":{"type":"integer"},"status":{"type":"string"},"notes":{"type":"string"}},"required":["customer_id","status"]},update_crm,True),
 "generate_report": Tool("generate_report","Summarise outputs gathered during this run.","low",{"type":"object","properties":{"title":{"type":"string"},"items":{"type":"array","items":{"type":"string"}}},"required":["title","items"]},generate_report),
 "fetch_live_data": Tool("fetch_live_data","Fetch a public exchange-rate endpoint.","medium",{"type":"object","properties":{"base":{"type":"string"},"target":{"type":"string"}},"required":["base","target"]},fetch_live_data),
}
