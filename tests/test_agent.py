from app.agent import start_run,review_action

def test_approval_pauses_and_resumes():
    paused=start_run("Summarise March sales and draft an email to the sales head")
    assert paused["status"]=="paused"
    done=review_action(paused["pending_action_id"],True,"Reviewer A","Approved")
    assert done["status"]=="completed"

def test_rejected_action_is_reported():
    paused=start_run("Draft an email to the sales head")
    done=review_action(paused["pending_action_id"],False,"Reviewer B","Not authorised")
    assert done["status"]=="completed"
    rejected=next(x for x in done["results"] if x["tool"]=="draft_email")
    assert rejected["result"]["status"]=="rejected"
