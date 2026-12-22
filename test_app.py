import os
os.environ.setdefault("SECRET_KEY", "test")
from app import app

def client():
    c = app.test_client()
    with c.session_transaction() as s:
        s["csrf"] = "t"
    return c

def test_admin_needs_login():
    assert "/login" in client().get("/admin").headers["Location"]

def test_post_without_token_is_blocked():
    assert client().post("/order", json={}).status_code == 400

def test_empty_cart_is_rejected():
    r = client().post("/order", json={"name": "A", "table": "1", "cart": []},
                      headers={"X-CSRF-Token": "t"})
    assert r.status_code == 400 and "error" in r.get_json()