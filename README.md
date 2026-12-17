# Spendwise: Personal Expense Tracker

Flask + MySQL web app to record, filter and analyse daily expenses.

**Features:** register / log in / log out, dashboard totals, add / edit / delete expenses,
search, filter and sort, monthly and category reports with Chart.js, mobile-friendly layout.

---

## 1. Architecture

```
Browser (HTML, CSS, JS, Chart.js)
        │  HTTP requests and form posts
        ▼
Flask (app.py): routes, validation, sessions, password hashing
        │  parameterized SQL (PyMySQL)
        ▼
MySQL database "expense_tracker":  users (1) ──< expenses (many)
```

```
expense_tracker/
├── app.py              Backend: every route and database query
├── config.py           Settings read from environment variables
├── requirements.txt    Python packages
├── schema.sql          Creates the database and tables
├── test_app.py         Automated tests
├── .env.example        Template for your private .env file
├── .gitignore          Files Git must not upload
├── README.md           This guide
├── templates/
│   ├── base.html       Shared layout (sidebar, messages, scripts)
│   ├── login.html      register.html
│   ├── dashboard.html  add_expense.html   edit_expense.html
│   ├── expenses.html   reports.html       error.html
└── static/
    ├── css/style.css   All styling
    └── js/script.js    Menu, delete confirmation, charts
```

## 2. What each file does and how it works

| File (location) | Purpose | How it works |
|---|---|---|
| `config.py` (root) | Keeps settings out of the code | `load_dotenv()` reads `.env`; `Config` holds the values Flask uses. |
| `schema.sql` (root) | Database design | `users.email` is UNIQUE. `expenses.user_id` is a foreign key to `users.id`, so deleting a user deletes their expenses. Money is `DECIMAL`, not float, so totals are exact. |
| `app.py` (root) | The server | Explained below. |
| `requirements.txt` (root) | Dependencies | `pip` installs Flask, PyMySQL (MySQL driver), cryptography (needed for MySQL 8 login) and python-dotenv. |
| `test_app.py` (root) | Checks the app | Creates temporary users, exercises each feature, then deletes them. |
| `templates/base.html` | Page skeleton | Other pages `extends` it and fill the `content` block (or `auth` when logged out). |
| `templates/login.html`, `register.html` | Account forms | Post back to Flask with a hidden security token. |
| `templates/dashboard.html` | Overview | Four cards, a 6-month chart, category bars and the 5 latest expenses. |
| `templates/add_expense.html`, `edit_expense.html` | Expense forms | Same fields; edit is pre-filled from the database. |
| `templates/expenses.html` | History | Filter form uses GET, so filters appear in the URL. Delete is a POST form. |
| `templates/reports.html` | Analytics | Pick a month to see its total and category split, plus a 12-month trend. |
| `templates/error.html` | Friendly errors | Shown for bad requests, missing pages and database failures. |
| `static/css/style.css` | Design | CSS variables for colours; media queries turn the sidebar into a menu and table rows into cards on phones. |
| `static/js/script.js` | Browser behaviour | Reads chart data from `data-` attributes and draws it with Chart.js. |

### Inside app.py
- **Database helpers** (`query`, `execute`): one connection per request, closed afterwards.
- **`login_required`**: sends logged-out visitors to the login page.
- **CSRF check**: every POST must carry a secret token, so another website cannot act as you.
- **`validate_expense`**: rejects empty titles, bad amounts, unknown categories and future dates.
- **Privacy**: every expense query includes `user_id = <logged-in user>`. Another user's expense gives "404 Not found".
- **SQL injection**: user values are passed as `%s` parameters. Sorting only allows the four fixed options.
- **Passwords**: stored as Werkzeug hashes. The `password` column never holds the real password.

---

## 3. Setup

### Step 1: Install Python (3.10 or newer)
Download from https://www.python.org/downloads/ . On Windows tick **Add Python to PATH**.
Check with `python --version` (Mac/Linux: `python3 --version`).

### Step 2: Install MySQL
- **Windows:** MySQL Installer from https://dev.mysql.com/downloads/ (Server + Workbench). Set and remember the root password.
- **macOS:** `brew install mysql && brew services start mysql`
- **Ubuntu:** `sudo apt install mysql-server && sudo systemctl start mysql`

### Step 3: Create the database
Open the project folder in VS Code (**File > Open Folder**), then open a terminal (**Terminal > New Terminal**).

```bash
mysql -u root -p -e "source schema.sql"
```
(Ubuntu: `sudo mysql < schema.sql`.) If `mysql` is not recognised on Windows, open `schema.sql`
in MySQL Workbench and click the lightning button.

Then create a limited user for the app. Run this in the MySQL prompt or Workbench, with your own password:
```sql
CREATE USER 'expense_user'@'localhost' IDENTIFIED BY 'ChooseAStrongPassword';
GRANT SELECT, INSERT, UPDATE, DELETE ON expense_tracker.* TO 'expense_user'@'localhost';
```

### Step 4: Install the project packages
Windows (PowerShell):
```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
If activation is blocked, run `Set-ExecutionPolicy -Scope Process RemoteSigned` first.

macOS / Linux:
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Step 5: Add your credentials
Copy the template (`copy .env.example .env` on Windows, `cp .env.example .env` elsewhere) and edit `.env`:

- `DB_PASSWORD`: the password from Step 3
- `SECRET_KEY`: generate one with `python -c "import secrets; print(secrets.token_hex(32))"`
- `CURRENCY`: `₹` by default; change it if you like

Save `.env` as UTF-8 (VS Code does this by default).

### Step 6: Run
```bash
python app.py
```
Open http://127.0.0.1:5000 , create an account and add an expense. Stop with `Ctrl+C`.

Charts and the web font load from the internet, so stay online.

---

## 4. Testing

### Automated
With MySQL running and `.env` filled in:
```bash
python -m unittest -v
```
You should see 7 tests and `OK`.

### Manual checklist
| Test | Steps | Expected |
|---|---|---|
| Register and log in | Create an account, log out, log in | Dashboard opens |
| Wrong password | Log in with a wrong one | Error message |
| Add | Add ₹100 Food and ₹50 Bills dated today | Today, month and total show ₹150; count is 2 |
| Edit / delete | Change ₹100 to ₹200, delete the Bills item | Totals show ₹200 |
| Filters | Choose category, dates, search, sort | Table matches |
| Reports | Open Reports, pick a month | Total and charts match |
| Database | Stop MySQL and refresh | "Database problem" page |
| Privacy | Register a second account | It sees none of the first account's data |

## 5. Common problems
| Message | Fix |
|---|---|
| `SECRET_KEY is missing` | Create `.env` (Step 5). |
| "Database problem" page | Start MySQL; check `DB_USER` and `DB_PASSWORD`. The terminal shows the exact error. |
| `ModuleNotFoundError` | Activate `venv`, then `pip install -r requirements.txt`. |
| Port 5000 in use (common on macOS) | `flask --app app run --port 5001` |

---

## 6. Git and GitHub

Install Git from https://git-scm.com . `.gitignore` is already included and excludes `.env`.

```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
git init
git add .
git status          # .env must NOT be listed
git commit -m "Add personal expense tracker"
git branch -M main
```
On https://github.com/new create a repository named `expense-tracker` **without** a README or .gitignore. Then:
```bash
git remote add origin https://github.com/YOUR-USERNAME/expense-tracker.git
git push -u origin main
```
Later changes: `git add .`, `git commit -m "message"`, `git push`.

## Before putting it online
This setup is for running on your own computer. For public hosting, keep `FLASK_DEBUG=0`, use a
production server (such as Waitress or Gunicorn) behind HTTPS, set `SESSION_COOKIE_SECURE = True`,
and add a limit on repeated login attempts.
