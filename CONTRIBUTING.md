# Contributing

Thank you for helping improve the Transaction Intelligence Platform. Keep contributions focused, reviewable, and safe for a public synthetic-data project.

## Set up the project

From PowerShell in the repository root:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m backend.app.transaction_generator --count 1000 --seed 42 --output data\generated\transactions_1000.csv
```

## Validate changes

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m compileall -q backend database analytics web scripts
node --check web\static\app.js
.\.venv\Scripts\python.exe -m scripts.check_repository_hygiene
git diff --check
```

PostgreSQL tests require an isolated `TEST_DATABASE_URL` whose database name contains `test`. Never point integration tests at an unknown, shared, or production database.

## Change expectations

- Keep Python typed where practical, readable, modular, and covered by focused tests.
- Preserve integer-cent money, timezone-aware UTC timestamps, deterministic ordering, and sanitized errors.
- Keep business logic outside CLI, route, persistence, and browser presentation code.
- Use descriptive branch names and Conventional Commit-style messages where practical.
- Keep pull requests small enough to review and explain the behavior, tests, and limitations.
- Do not commit generated CSVs, reports, caches, browser output, `.env`, credentials, or database files.
- Do not add real names, emails, phone numbers, account/card numbers, addresses, credentials, or other real financial/customer data.

## Security reports

Do not open a public issue containing a secret, exploit detail, personal data, or private system information. Follow [SECURITY.md](SECURITY.md) and share only the minimum information needed through a private repository-owner channel.
