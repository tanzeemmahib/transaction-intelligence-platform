# 90-second recruiter demo

Use the local URL or an owner-verified public URL. Mention that every record is synthetic and every anomaly is a review signal, not a fraud conclusion.

1. **Frame the system (10 seconds).** “This is a deterministic transaction-intelligence platform: Python generates synthetic Canadian payments, PostgreSQL models them relationally, and one typed analytics engine serves the CLI, reports, API, and dashboard.”
2. **Show the overview (15 seconds).** Point out the 1,000 transactions, approved value, approval rate, customer count, merchant locations, and reporting range. Explain that approved value excludes declined, pending, and reversed activity.
3. **Filter safely (15 seconds).** Select a province, category, or status and apply it. Note that the server filters typed transactions and calls the existing analytics engine; JavaScript does not recompute financial metrics.
4. **Explore an entity (10 seconds).** Show a top customer or merchant location. Mention that merchant identity preserves the composite `merchant_id + city + province` key.
5. **Inspect a review signal (15 seconds).** Expand an anomaly to show reason, evidence, severity, and versioned rule. Say explicitly that this is deterministic, explainable triage—not machine learning and not proof of fraud.
6. **Export evidence (10 seconds).** Download `report.json`. Explain that exports use the same report object as the UI and remain deterministic for one immutable snapshot.
7. **Close with engineering proof (15 seconds).** Mention exact integer cents, timezone-aware UTC data, normalized PostgreSQL constraints, offline/unit/API tests, isolated PostgreSQL CI, real Chromium flows, security headers, bounded requests/exports, sanitized errors, and structured request IDs.

If the hosted free service is waking from idle, use that moment honestly: explain the free-tier cold-start limitation and switch to the already-running local demo if time is tight.
