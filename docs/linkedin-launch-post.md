# LinkedIn launch post

I’m preparing to publish v1.0 of my Transaction Intelligence Platform, a project I built to connect the topics I’ve been learning in Python, SQL, backend engineering, testing, and fintech system design.

The platform generates deterministic synthetic Canadian transactions, stores them in a normalized PostgreSQL model, and analyzes them through one typed Python domain layer. That same logic powers a CLI, deterministic JSON/CSV reports, a read-only FastAPI API, and a responsive dashboard.

A few details I’m proud of: money stays in integer cents, timestamps are timezone-aware, merchant locations preserve a composite identity, and eight versioned anomaly rules explain exactly why a transaction or merchant was flagged. Those flags are review signals, not fraud conclusions.

The current local release suite has 258 passing tests, plus six Playwright Chromium flows. PostgreSQL integration tests are isolated and configured for CI; they skip locally when a safe test database is unavailable.

This is a synthetic portfolio demonstration, not a system for real financial data, and I plan to keep improving it through publication feedback, accessibility work, and measured performance refinements.

GitHub: `[GITHUB URL]`

Live demo: `[LIVE DEMO URL]`

#Python #PostgreSQL #FastAPI #SoftwareEngineering #Fintech
