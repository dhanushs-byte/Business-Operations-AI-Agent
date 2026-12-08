from app.db import init_db
from app.agent import start_run,review_action
from app.pdf_export import export_run

def demo(goal,approve=True):
    result=start_run(goal); print("START:",result)
    if result["status"]=="paused":
        result=review_action(result["pending_action_id"],approve,"Demo Reviewer","Approved for demo" if approve else "Rejected for demo")
        print("AFTER REVIEW:",result)
    return result
if __name__=="__main__":
    init_db()
    a=demo("Summarise March sales and draft an email to the sales head",True)
    b=demo("Draft an email to the sales head",False)
    print("PDF:",export_run(a["run_id"]))
