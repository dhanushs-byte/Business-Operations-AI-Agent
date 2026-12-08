import json
import httpx
from app.db import connection

def query_sales_db(month: str, region: str | None = None):
    # Fixed SQL templates only. The LLM cannot submit SQL text.
    sql = "SELECT month, region, amount FROM sales WHERE month = ?"
    params = [month]
    if region:
        sql += " AND region = ?"; params.append(region)
    sql += " ORDER BY region"
    with connection() as (conn, kind):
        if kind == "postgres":
            sql = sql.replace("?", "%s")
            with conn.cursor() as cur:
                cur.execute(sql, params); rows = cur.fetchall()
                return [{"month":r[0],"region":r[1],"amount":float(r[2])} for r in rows]
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

def search_knowledge_base(query: str):
    docs = {
      "leave_policy": "Employees receive 12 casual leaves per calendar year. Casual leave requests should be submitted to the reporting manager. Unused casual leave is not carried forward.",
      "expense_policy": "Business expenses require receipts and manager approval before reimbursement.",
      "remote_work": "Remote work requests should be approved by the reporting manager."
    }
    terms = set(query.lower().split())
    ranked = sorted(((len(terms & set(text.lower().split())), key, text) for key,text in docs.items()), reverse=True)
    return [{"document":k,"content":v} for score,k,v in ranked if score > 0][:2]

def draft_email(to: str, subject: str, body: str):
    # Mock only: no email is sent by this function.
    return {"status":"draft_created","to":to,"subject":subject,"body":body,"sent":False}

def update_crm(customer_id: int, status: str, notes: str = ""):
    with connection() as (conn, kind):
        if kind == "postgres":
            with conn.cursor() as cur:
                cur.execute("UPDATE crm_customers SET status=%s, notes=%s WHERE id=%s RETURNING id,name,status",(status,notes,customer_id)); row=cur.fetchone()
                if not row: return {"status":"not_found","customer_id":customer_id}
                return {"status":"updated","customer_id":row[0],"name":row[1],"new_status":row[2]}
        cur=conn.execute("UPDATE crm_customers SET status=?, notes=? WHERE id=?",(status,notes,customer_id)); conn.commit()
        if not cur.rowcount: return {"status":"not_found","customer_id":customer_id}
        return {"status":"updated","customer_id":customer_id,"new_status":status}

def generate_report(title: str, items: list[str]):
    return {"title":title,"summary":"\n".join(f"- {x}" for x in items),"item_count":len(items)}

def fetch_live_data(base: str, target: str):
    base, target = base.upper(), target.upper()
    url = f"https://open.er-api.com/v6/latest/{base}"
    try:
        response=httpx.get(url, timeout=8); response.raise_for_status(); data=response.json()
        rate=data.get("rates",{}).get(target)
        if rate is None: return {"status":"error","message":"Currency not found"}
        return {"status":"success","base":base,"target":target,"rate":rate,"source":"open.er-api.com"}
    except Exception as exc:
        return {"status":"unavailable","message":str(exc)[:200]}
