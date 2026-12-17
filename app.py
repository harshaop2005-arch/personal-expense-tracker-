"""Personal Expense Tracker - Flask application."""
import re
import secrets
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import wraps

import pymysql
from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config

app = Flask(__name__)
app.config.from_object(Config)

if not app.config["SECRET_KEY"]:
    raise RuntimeError("SECRET_KEY is missing. Copy .env.example to .env and set it.")

CATEGORIES = ["Food", "Transportation", "Shopping", "Education",
              "Entertainment", "Healthcare", "Bills", "Other"]

# Only these ORDER BY clauses can ever reach the database
SORT_OPTIONS = {
    "date_desc": "expense_date DESC, id DESC",
    "date_asc": "expense_date ASC, id ASC",
    "amount_desc": "amount DESC, id DESC",
    "amount_asc": "amount ASC, id ASC",
}

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------- database
def get_db():
    """Open one database connection per request and reuse it."""
    if "db" not in g:
        g.db = pymysql.connect(
            host=app.config["DB_HOST"],
            port=app.config["DB_PORT"],
            user=app.config["DB_USER"],
            password=app.config["DB_PASSWORD"],
            database=app.config["DB_NAME"],
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=True,
        )
    return g.db


@app.teardown_appcontext
def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, params=()):
    """Run a SELECT and return all rows. Values are always passed separately."""
    with get_db().cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def query_one(sql, params=()):
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql, params=()):
    """Run INSERT / UPDATE / DELETE."""
    with get_db().cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.rowcount


# ---------------------------------------------------------------- security
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "info")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


@app.before_request
def check_csrf():
    """Every POST form must send back the secret token we gave it."""
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
            abort(400, "Your form expired. Go back, refresh the page and try again.")


@app.after_request
def no_cache(response):
    """Stop the Back button showing private pages after logout."""
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.context_processor
def inject_globals():
    return {"csrf_token": csrf_token, "categories": CATEGORIES,
            "currency": app.config["CURRENCY"]}


@app.template_filter("money")
def money(value):
    return f"{app.config['CURRENCY']}{(value or 0):,.2f}"


# ---------------------------------------------------------------- helpers
def parse_date(text):
    """Turn 'YYYY-MM-DD' into a date, or None if invalid."""
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def shift_month(first_day, months):
    """Move the 1st of a month forwards or backwards by some months."""
    index = first_day.year * 12 + first_day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def validate_expense(form):
    """Check the expense form. Returns (clean_data, list_of_errors)."""
    errors = []
    title = form.get("title", "").strip()
    category = form.get("category", "")
    description = form.get("description", "").strip().replace("\r\n", "\n")
    expense_date = parse_date(form.get("expense_date", ""))

    if not title or len(title) > 100:
        errors.append("Title is required (maximum 100 characters).")

    amount = None
    try:
        amount = Decimal(form.get("amount", "").strip())
        if (not amount.is_finite() or not Decimal("0.01") <= amount <= Decimal("99999999.99")
                or amount != amount.quantize(Decimal("0.01"))):
            errors.append("Amount must be between 0.01 and 99,999,999.99 with at most 2 decimals.")
    except InvalidOperation:
        errors.append("Enter a valid amount.")

    if category not in CATEGORIES:
        errors.append("Choose a category from the list.")
    if expense_date is None or not date(2000, 1, 1) <= expense_date <= date.today():
        errors.append("Date must be between 1 Jan 2000 and today.")
    if len(description) > 500:
        errors.append("Description can be at most 500 characters.")

    data = {"title": title, "amount": amount, "category": category,
            "expense_date": expense_date, "description": description}
    return data, errors


def get_own_expense(expense_id):
    """Fetch an expense ONLY if it belongs to the logged-in user."""
    expense = query_one("SELECT * FROM expenses WHERE id = %s AND user_id = %s",
                        (expense_id, session["user_id"]))
    if expense is None:
        abort(404)
    return expense


def monthly_totals(months):
    """Totals for the last `months` months, including months with no spending."""
    this_month = date.today().replace(day=1)
    start = shift_month(this_month, -(months - 1))
    end = shift_month(this_month, 1)
    rows = query(
        "SELECT YEAR(expense_date) AS y, MONTH(expense_date) AS m, "
        "       SUM(amount) AS total, COUNT(*) AS count "
        "FROM expenses WHERE user_id = %s AND expense_date >= %s AND expense_date < %s "
        "GROUP BY y, m",
        (session["user_id"], start, end))
    found = {(r["y"], r["m"]): r for r in rows}

    result = []
    for i in range(months):
        month = shift_month(start, i)
        row = found.get((month.year, month.month), {})
        result.append({"label": month.strftime("%b %Y"),
                       "total": float(row.get("total") or 0),
                       "count": row.get("count", 0)})
    return result


def category_totals(month_start):
    return query(
        "SELECT category, SUM(amount) AS total, COUNT(*) AS count FROM expenses "
        "WHERE user_id = %s AND expense_date >= %s AND expense_date < %s "
        "GROUP BY category ORDER BY total DESC",
        (session["user_id"], month_start, shift_month(month_start, 1)))


# ---------------------------------------------------------------- authentication
@app.route("/")
def index():
    return redirect(url_for("dashboard" if "user_id" in session else "login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        errors = []
        if not 2 <= len(name) <= 100:
            errors.append("Name must be 2 to 100 characters.")
        if len(email) > 150 or not EMAIL_PATTERN.match(email):
            errors.append("Enter a valid email address.")
        if not 8 <= len(password) <= 128:
            errors.append("Password must be 8 to 128 characters.")
        if password != confirm:
            errors.append("Passwords do not match.")

        if not errors:
            try:
                execute("INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                        (name, email, generate_password_hash(password)))
                flash("Account created. Please log in.", "success")
                return redirect(url_for("login"))
            except pymysql.IntegrityError:
                errors.append("An account with this email already exists.")

        for error in errors:
            flash(error, "error")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = query_one("SELECT * FROM users WHERE email = %s", (email,))

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.", "error")

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------- pages
@app.route("/dashboard")
@login_required
def dashboard():
    today = date.today()
    month_start = today.replace(day=1)
    next_month = shift_month(month_start, 1)

    stats = query_one(
        "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS count, "
        "  COALESCE(SUM(CASE WHEN expense_date >= %s AND expense_date < %s "
        "               THEN amount ELSE 0 END), 0) AS month, "
        "  COALESCE(SUM(CASE WHEN expense_date = %s THEN amount ELSE 0 END), 0) AS today "
        "FROM expenses WHERE user_id = %s",
        (month_start, next_month, today, session["user_id"]))

    recent = query(
        "SELECT * FROM expenses WHERE user_id = %s "
        "ORDER BY expense_date DESC, id DESC LIMIT 5", (session["user_id"],))

    return render_template("dashboard.html", stats=stats, recent=recent,
                           today=today, monthly=monthly_totals(6),
                           by_category=category_totals(month_start))


@app.route("/expenses")
@login_required
def expenses():
    search = request.args.get("search", "").strip()[:100]
    category = request.args.get("category", "")
    date_from = parse_date(request.args.get("date_from"))
    date_to = parse_date(request.args.get("date_to"))
    sort = request.args.get("sort", "date_desc")
    if sort not in SORT_OPTIONS:
        sort = "date_desc"
    if category not in CATEGORIES:
        category = ""

    where = ["user_id = %s"]
    params = [session["user_id"]]
    if search:
        # Treat % and _ typed by the user as normal characters
        safe = search.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        where.append("title LIKE %s ESCAPE '!'")
        params.append(f"%{safe}%")
    if category:
        where.append("category = %s")
        params.append(category)
    if date_from:
        where.append("expense_date >= %s")
        params.append(date_from)
    if date_to:
        where.append("expense_date <= %s")
        params.append(date_to)

    # Only fixed text is joined into the SQL; every user value is in `params`
    sql = (f"SELECT * FROM expenses WHERE {' AND '.join(where)} "
           f"ORDER BY {SORT_OPTIONS[sort]}")
    rows = query(sql, params)

    filters = {"search": search, "category": category, "sort": sort,
               "date_from": date_from or "", "date_to": date_to or ""}
    return render_template("expenses.html", expenses=rows, filters=filters,
                           total=sum((r["amount"] for r in rows), Decimal("0")),
                           filtered=bool(search or category or date_from or date_to))


@app.route("/expenses/add", methods=["GET", "POST"])
@login_required
def add_expense():
    form = {"expense_date": date.today().isoformat()}

    if request.method == "POST":
        form = request.form
        data, errors = validate_expense(request.form)
        if not errors:
            execute(
                "INSERT INTO expenses "
                "(user_id, title, amount, category, expense_date, description) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (session["user_id"], data["title"], data["amount"],
                 data["category"], data["expense_date"], data["description"]))
            flash("Expense added.", "success")
            return redirect(url_for("expenses"))
        for error in errors:
            flash(error, "error")

    return render_template("add_expense.html", form=form, today=date.today())


@app.route("/expenses/<int:expense_id>/edit", methods=["GET", "POST"])
@login_required
def edit_expense(expense_id):
    form = get_own_expense(expense_id)

    if request.method == "POST":
        form = request.form
        data, errors = validate_expense(request.form)
        if not errors:
            execute(
                "UPDATE expenses SET title = %s, amount = %s, category = %s, "
                "expense_date = %s, description = %s WHERE id = %s AND user_id = %s",
                (data["title"], data["amount"], data["category"], data["expense_date"],
                 data["description"], expense_id, session["user_id"]))
            flash("Expense updated.", "success")
            return redirect(url_for("expenses"))
        for error in errors:
            flash(error, "error")

    return render_template("edit_expense.html", form=form, today=date.today(),
                           expense_id=expense_id)


@app.route("/expenses/<int:expense_id>/delete", methods=["POST"])
@login_required
def delete_expense(expense_id):
    deleted = execute("DELETE FROM expenses WHERE id = %s AND user_id = %s",
                      (expense_id, session["user_id"]))
    if not deleted:
        abort(404)
    flash("Expense deleted.", "success")
    return redirect(url_for("expenses"))


@app.route("/reports")
@login_required
def reports():
    this_month = date.today().replace(day=1)
    chosen = parse_date(request.args.get("month", "") + "-01")
    if chosen is None or not date(2000, 1, 1) <= chosen <= this_month:
        chosen = this_month

    by_category = category_totals(chosen)
    total = sum((r["total"] for r in by_category), Decimal("0"))
    return render_template("reports.html", month=chosen, this_month=this_month,
                           by_category=by_category, total=total,
                           count=sum(r["count"] for r in by_category),
                           monthly=monthly_totals(12))


# ---------------------------------------------------------------- errors
def error_page(code, title, message):
    return render_template("error.html", code=code, title=title, message=message), code


@app.errorhandler(400)
def bad_request(error):
    return error_page(400, "Bad request", error.description)


@app.errorhandler(404)
def not_found(_error):
    return error_page(404, "Not found", "That page or expense does not exist.")


@app.errorhandler(pymysql.MySQLError)
def database_error(error):
    app.logger.error("Database error: %s", error)
    return error_page(500, "Database problem",
                      "Could not talk to MySQL. Check that it is running and your .env values are correct.")


@app.errorhandler(500)
def server_error(_error):
    return error_page(500, "Something went wrong", "Please try again.")


if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])
