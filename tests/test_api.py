from fastapi.testclient import TestClient
from app.main import app

def test_health_and_runs():
    c=TestClient(app); assert c.get("/health").json()["status"]=="ok"
    r=c.post("/runs",json={"goal":"What is our leave policy?"}); assert r.status_code==200
    assert c.get("/runs").status_code==200
    assert c.get("/runs/"+r.json()["run_id"]).status_code==200
