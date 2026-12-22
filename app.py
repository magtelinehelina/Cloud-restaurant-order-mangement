import os, secrets
from contextlib import contextmanager
from datetime import date, datetime
from functools import wraps
from zoneinfo import ZoneInfo
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, abort, flash

load_dotenv()
app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
FLOW = ["Pending", "Preparing", "Ready", "Completed"]
TZ = "Asia/Kolkata"
DAY = f"(created_at AT TIME ZONE '{TZ}')::date"

@contextmanager
def db():
    """One transaction: commits on success, rolls back on error."""
    con = psycopg2.connect(os.environ["DATABASE_URL"], cursor_factory=RealDictCursor)
    try:
        with con, con.cursor() as cur:
            yield cur
    finally:
        con.close()

def query(sql, args=()):
    with db() as cur:
        cur.execute(sql, args)
        return cur.fetchall() if cur.description else []

@app.cli.command("init-db")
def init_db():
    with db() as cur, open("schema.sql", encoding="utf-8") as f:
        cur.execute(f.read())
    print("Database ready")

@app.context_processor
def csrf():
    session.setdefault("csrf", secrets.token_hex(16))
    return {"csrf": session["csrf"], "flow": FLOW}

@app.before_request
def check_csrf():
    if request.method == "POST":
        sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf")
        if not sent or sent != session.get("csrf"):
            abort(400, "Session expired. Refresh the page and try again.")

def staff_only(view):
    @wraps(view)
    def wrapper(*a, **kw):
        if not session.get("staff"):
            return redirect(url_for("login"))
        return view(*a, **kw)
    return wrapper

def with_lines(orders):
    for o in orders:
        o["lines"] = query("SELECT name, price, qty FROM order_items WHERE order_id=%s", (o["id"],))
    return orders

@app.route("/")
def menu():
    foods = query("SELECT * FROM foods WHERE available ORDER BY category, name")
    cats = sorted({f["category"] for f in foods})
    return render_template("menu.html", foods=foods, cats=cats)

@app.post("/order")
def place_order():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()[:60]
    table = str(data.get("table", "")).strip()[:10]
    try:
        cart = {int(i["id"]): int(i["qty"]) for i in data["cart"]}
    except (KeyError, TypeError, ValueError):
        cart = {}
    if not name or not table or not cart or any(q < 1 or q > 20 for q in cart.values()):
        return jsonify(error="Enter your name, table and 1 to 20 of each item."), 400
    with db() as cur:
        # Prices come from the database, never from the browser
        cur.execute("SELECT * FROM foods WHERE available AND id = ANY(%s)", (list(cart),))
        foods = cur.fetchall()
        if len(foods) != len(cart):
            return jsonify(error="An item is no longer available. Refresh the menu."), 400
        number = "ORD-" + secrets.token_hex(4).upper()
        total = sum(f["price"] * cart[f["id"]] for f in foods)
        cur.execute("INSERT INTO orders(order_no, customer, table_no, total) VALUES(%s,%s,%s,%s) RETURNING id",
                    (number, name, table, total))
        oid = cur.fetchone()["id"]
        for f in foods:
            cur.execute("INSERT INTO order_items(order_id, food_id, name, price, qty) VALUES(%s,%s,%s,%s,%s)",
                        (oid, f["id"], f["name"], f["price"], cart[f["id"]]))
    return jsonify(order_no=number, url=url_for("track", no=number))

@app.route("/track")
def track():
    no = request.args.get("no", "").strip().upper()
    found = with_lines(query("SELECT * FROM orders WHERE order_no=%s", (no,))) if no else []
    return render_template("track.html", no=no, order=found[0] if found else None)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        given = request.form.get("password", "").encode()
        if secrets.compare_digest(given, os.environ["ADMIN_PASSWORD"].encode()):
            session["staff"] = True
            return redirect(url_for("admin"))
        flash("Wrong password. Try again.")
    return render_template("login.html")

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("menu"))

@app.route("/kitchen")
@staff_only
def kitchen():
    orders = query("SELECT * FROM orders WHERE status <> 'Completed' ORDER BY created_at")
    return render_template("kitchen.html", orders=with_lines(orders))

@app.post("/kitchen/<int:oid>")
@staff_only
def advance(oid):
    current = request.form.get("status")
    if current in FLOW[:-1]:
        query("UPDATE orders SET status=%s WHERE id=%s AND status=%s",
              (FLOW[FLOW.index(current) + 1], oid, current))
    return redirect(url_for("kitchen"))

@app.route("/admin")
@staff_only
def admin():
    try:
        day = date.fromisoformat(request.args.get("day", ""))
    except ValueError:
        day = datetime.now(ZoneInfo(TZ)).date()
    stats = query(f"""SELECT COUNT(*) orders,
        COALESCE(SUM(total) FILTER (WHERE status='Completed'),0) sales,
        COUNT(*) FILTER (WHERE status<>'Completed') active
        FROM orders WHERE {DAY}=%s""", (day,))[0]
    orders = query(f"SELECT * FROM orders WHERE {DAY}=%s ORDER BY created_at DESC", (day,))
    week = query(f"""SELECT to_char(d,'DD Mon') label, COALESCE(SUM(total),0)::float value
        FROM generate_series(%s::date - 6, %s::date, '1 day') d
        LEFT JOIN orders ON {DAY}=d::date AND status='Completed'
        GROUP BY d ORDER BY d""", (day, day))
    top = query(f"""SELECT name label, SUM(qty)::int value FROM order_items
        JOIN orders ON orders.id=order_id WHERE {DAY}=%s
        GROUP BY name ORDER BY value DESC LIMIT 5""", (day,))
    return render_template("admin.html", day=day, stats=stats, orders=orders, week=week, top=top)

@app.route("/admin/menu")
@staff_only
def manage():
    foods = query("SELECT * FROM foods ORDER BY category, name")
    edit = next((f for f in foods if f["id"] == request.args.get("edit", type=int)), None)
    return render_template("manage.html", foods=foods, edit=edit)

@app.post("/admin/menu/save")
@staff_only
def save_food():
    f = request.form
    name, cat = f.get("name", "").strip()[:80], f.get("category", "").strip()[:40]
    price = f.get("price", type=float)
    if not name or not cat or price is None or not 0 < price < 100000:
        flash("Enter a name, a category and a price above 0.")
        return redirect(url_for("manage"))
    values = (name, cat, price, f.get("emoji", "").strip()[:8] or "🍽️", "available" in f)
    fid = f.get("id", type=int)
    if fid:
        query("UPDATE foods SET name=%s, category=%s, price=%s, emoji=%s, available=%s WHERE id=%s", values + (fid,))
    else:
        query("INSERT INTO foods(name, category, price, emoji, available) VALUES(%s,%s,%s,%s,%s)", values)
    flash("Item saved.")
    return redirect(url_for("manage"))

@app.post("/admin/menu/<int:fid>/delete")
@staff_only
def delete_food(fid):
    query("DELETE FROM foods WHERE id=%s", (fid,))
    flash("Item deleted.")
    return redirect(url_for("manage"))

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")