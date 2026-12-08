from tools.business_tools import query_sales_db,search_knowledge_base,draft_email,generate_report,update_crm

def test_sales_tool_uses_filters_not_raw_sql():
    rows=query_sales_db("March"); assert len(rows)==3 and sum(x["amount"] for x in rows)==482000

def test_sales_region_filter(): assert len(query_sales_db("March","North"))==1

def test_knowledge_base(): assert "12 casual leaves" in search_knowledge_base("casual leave")[0]["content"]

def test_draft_is_mock_only(): assert draft_email("x@example.com","s","b")["sent"] is False

def test_generate_report(): assert generate_report("t",["a"])["item_count"]==1

def test_crm_update(): assert update_crm(1,"contacted")["status"]=="updated"
