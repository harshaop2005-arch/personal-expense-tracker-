"""Automated tests. Uses your real database, and removes its test users afterwards.
Run with:  python -m unittest -v
"""
import re
import unittest
import uuid
from datetime import date

from app import app, execute, query_one


class ExpenseTrackerTests(unittest.TestCase):
    def setUp(self):
        self.emails = []
        self.alice = self.new_user("Alice")
        self.bob = self.new_user("Bob")

    def tearDown(self):
        with app.app_context():
            for email in self.emails:  # expenses are removed by ON DELETE CASCADE
                execute("DELETE FROM users WHERE email = %s", (email,))

    # ---- helpers
    def token(self, client, path):
        html = client.get(path, follow_redirects=True).get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def post(self, client, path, data=None, token_page=None):
        data = dict(data or {}, csrf_token=self.token(client, token_page or path))
        return client.post(path, data=data, follow_redirects=True)

    def new_user(self, name):
        client = app.test_client()
        email = f"{name.lower()}-{uuid.uuid4().hex[:8]}@example.com"
        self.emails.append(email)
        self.post(client, "/register", {"name": name, "email": email,
                  "password": "secret-pass-1", "confirm_password": "secret-pass-1"})
        page = self.post(client, "/login", {"email": email, "password": "secret-pass-1"})
        self.assertIn("Recent transactions", page.get_data(as_text=True))
        return client

    def add(self, client, title="Lunch", amount="120.50", category="Food"):
        return self.post(client, "/expenses/add", {
            "title": title, "amount": amount, "category": category,
            "expense_date": date.today().isoformat(), "description": ""})

    def last_id(self, title):
        with app.app_context():
            return query_one("SELECT MAX(id) AS id FROM expenses WHERE title = %s", (title,))["id"]

    def text(self, client, path):
        return client.get(path).get_data(as_text=True)

    # ---- tests
    def test_password_is_hashed(self):
        with app.app_context():
            row = query_one("SELECT password FROM users WHERE email = %s", (self.emails[0],))
        self.assertNotIn("secret-pass-1", row["password"])

    def test_wrong_password_and_duplicate_email(self):
        client = app.test_client()
        page = self.post(client, "/login", {"email": self.emails[0], "password": "wrong-pass"})
        self.assertIn("Incorrect email or password", page.get_data(as_text=True))
        page = self.post(client, "/register", {"name": "Copy", "email": self.emails[0],
                         "password": "secret-pass-1", "confirm_password": "secret-pass-1"})
        self.assertIn("already exists", page.get_data(as_text=True))

    def test_add_edit_delete_and_totals(self):
        self.add(self.alice, "Lunch", "120.50")
        self.add(self.alice, "Bus", "30", "Transportation")
        self.assertIn(app.config["CURRENCY"] + "150.50", self.text(self.alice, "/dashboard"))
        lunch = self.last_id("Lunch")
        self.post(self.alice, f"/expenses/{lunch}/edit", {
            "title": "Dinner", "amount": "200", "category": "Food",
            "expense_date": date.today().isoformat(), "description": "x"})
        self.assertIn(app.config["CURRENCY"] + "230.00", self.text(self.alice, "/dashboard"))
        self.post(self.alice, f"/expenses/{lunch}/delete", token_page="/expenses")
        page = self.text(self.alice, "/expenses")
        self.assertNotIn("Dinner", page)
        self.assertIn(app.config["CURRENCY"] + "30.00", page)

    def test_filters_search_sort_and_reports(self):
        self.add(self.alice, "Pizza", "500", "Food")
        self.add(self.alice, "Cab", "90", "Transportation")
        self.assertNotIn(">Cab<", self.text(self.alice, "/expenses?category=Food"))
        self.assertNotIn(">Pizza<", self.text(self.alice, "/expenses?search=ca"))
        self.assertIn("No expenses match", self.text(self.alice, "/expenses?search=%25"))
        self.assertIn("No expenses match", self.text(self.alice, "/expenses?date_to=2001-01-01"))
        page = self.text(self.alice, "/expenses?sort=amount_asc")
        self.assertLess(page.index(">Cab<"), page.index(">Pizza<"))
        self.assertIn(app.config["CURRENCY"] + "590.00", self.text(self.alice, f"/reports?month={date.today():%Y-%m}"))
        self.assertIn("No expenses in", self.text(self.alice, "/reports?month=2001-01"))

    def test_invalid_input_is_rejected(self):
        for amount in ["0", "-5", "abc", "NaN", "Infinity", "1.234", "1e20"]:
            page = self.add(self.alice, "Bad", amount).get_data(as_text=True)
            self.assertNotIn("Expense added", page, amount)
        page = self.add(self.alice, "Bad", "5", "Hacking").get_data(as_text=True)
        self.assertNotIn("Expense added", page)
        self.assertEqual(self.alice.get("/expenses?sort=drop&date_from=zzz").status_code, 200)

    def test_users_cannot_touch_each_others_data(self):
        self.add(self.alice, "AliceSecret")
        secret = self.last_id("AliceSecret")
        self.assertNotIn("AliceSecret", self.text(self.bob, "/expenses"))
        self.assertNotIn("AliceSecret", self.text(self.bob, "/dashboard"))
        self.assertEqual(self.bob.get(f"/expenses/{secret}/edit").status_code, 404)
        response = self.post(self.bob, f"/expenses/{secret}/delete", token_page="/expenses/add")
        self.assertEqual(response.status_code, 404)
        self.assertIn("AliceSecret", self.text(self.alice, "/expenses"))

    def test_login_required_and_csrf(self):
        anonymous = app.test_client()
        for path in ["/dashboard", "/expenses", "/expenses/add", "/reports"]:
            self.assertEqual(anonymous.get(path).status_code, 302, path)
        self.assertEqual(self.alice.post("/expenses/add", data={}).status_code, 400)
        self.post(self.alice, "/logout", token_page="/dashboard")
        self.assertEqual(self.alice.get("/dashboard").status_code, 302)


if __name__ == "__main__":
    unittest.main()
