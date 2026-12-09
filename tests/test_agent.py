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


def test_invalid_action_id_returns_none():
    result = review_action(
        "invalid-action-id",
        True,
        "Reviewer C",
        "Test invalid ID"
    )
    assert result is None


def test_action_cannot_be_approved_twice():
    paused = start_run("Update the CRM customer status")

    assert paused["status"] == "paused"

    first = review_action(
        paused["pending_action_id"],
        True,
        "Reviewer D",
        "First approval"
    )

    assert first["status"] == "completed"

    second = review_action(
        paused["pending_action_id"],
        True,
        "Reviewer D",
        "Duplicate approval"
    )

    assert second["status"] == "already_reviewed"

from types import SimpleNamespace


def test_approval_blocked_when_token_budget_exceeded(monkeypatch):
    import app.agent as agent

    paused = agent.start_run("Update the CRM customer status")
    assert paused["status"] == "paused"

    monkeypatch.setattr(agent, "TOKEN_BUDGET", 0)

    result = agent.review_action(
        paused["pending_action_id"],
        True,
        "Reviewer E",
        "Approve CRM update"
    )

    assert result["status"] == "limit_reached"
    assert result["results"][-1]["result"]["status"] == "blocked"
    assert result["results"][-1]["result"]["reason"] == "Token budget exceeded"


def test_approval_blocked_by_output_guard(monkeypatch):
    import app.agent as agent

    paused = agent.start_run("Update the CRM customer status")
    assert paused["status"] == "paused"

    monkeypatch.setattr(
        agent,
        "output_guard",
        lambda result: (False, "Test security block")
    )

    result = agent.review_action(
        paused["pending_action_id"],
        True,
        "Reviewer F",
        "Approve CRM update"
    )

    assert result["status"] == "completed"
    assert result["results"][0]["result"]["status"] == "blocked"
    assert result["results"][0]["result"]["reason"] == "Test security block"


def test_approval_handles_tool_execution_exception(monkeypatch):
    import app.agent as agent

    paused = agent.start_run("Update the CRM customer status")
    assert paused["status"] == "paused"

    def failing_tool(**kwargs):
        raise RuntimeError("Simulated CRM failure")

    monkeypatch.setitem(
        agent.TOOLS,
        "update_crm",
        SimpleNamespace(
            approval_required=True,
            function=failing_tool
        )
    )

    result = agent.review_action(
        paused["pending_action_id"],
        True,
        "Reviewer G",
        "Approve CRM update"
    )

    assert result["status"] == "completed"
    assert result["results"][0]["result"]["status"] == "error"
    assert "Simulated CRM failure" in result["results"][0]["result"]["reason"]
