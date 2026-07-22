# Manual Render deployment guide

The repository contains a Render Blueprint for one native Python web service. It deliberately creates no database, disk, background worker, paid resource, or automatic deployment. The build creates the same 1,000-row seed-42 synthetic CSV used by the local demonstration.

Nothing is deployed by this repository alone. Deployment remains an explicit account-owner action after code is reviewed and pushed to a remote repository.

## Why this target

Render can run a Python web service directly from `render.yaml`, provides managed TLS and a public URL, and currently offers a free web-service option suitable for a portfolio demo. The important trade-off is cold starts: a free service can spin down after inactivity. The project avoids a hosted PostgreSQL dependency because a free Render Postgres database has a limited lifetime and the public demo does not need mutable storage.

Relevant platform references:

- <https://render.com/docs/blueprint-spec>
- <https://render.com/docs/free>
- <https://render.com/docs/python-version>

Platform offers can change; review the provider's current terms before creating anything.

## Configuration supplied by the Blueprint

`render.yaml` selects Python, the free plan, health path `/health/ready`, and manual deployment (`autoDeployTrigger: off`). It installs runtime dependencies, generates exactly 1,000 synthetic transactions with seed 42, then starts `python -m web.cli`.

Production settings enforce:

- CSV mode with the fixed repository-relative demonstration path;
- debug and interactive API docs disabled;
- an explicit allowed host;
- application-level proxy-header trust disabled, avoiding a false promise that a forwarded address is an authenticated client identity;
- conservative API/export rate limits and export size limit;
- structured logs and readiness-based health checks.

API/dashboard responses are not stored by intermediaries; static CSS and JavaScript advertise a one-hour cache lifetime. Render terminates public TLS before forwarding traffic to the private service port.

No password, database URL, API key, or secret belongs in the Blueprint.

## Account-owner deployment steps

1. Run every validation command from the root README and inspect the staged diff.
2. Push the reviewed commits to a repository you control. This project does not do that automatically.
3. In Render, create a new **Blueprint** and select that repository.
4. Review the proposed resource before applying it. It should contain exactly one free Python web service and no database.
5. If Render assigns a hostname other than `transaction-intelligence-platform.onrender.com`, change `TIP_ALLOWED_HOSTS` in the Render environment to the exact assigned hostname before the first public request.
6. Leave automatic deployment disabled. Trigger a manual deploy for the reviewed commit.
7. Wait for `/health/ready` to pass. A first request after inactivity may be slow on the free plan.
8. Run the checks below from a separate terminal and complete the recruiter demo script.

PowerShell verification, replacing the placeholder with the exact HTTPS origin:

```powershell
$demoOrigin = "https://YOUR-SERVICE.onrender.com"
Invoke-RestMethod "$demoOrigin/health/live"
Invoke-RestMethod "$demoOrigin/health/ready"
(Invoke-WebRequest -UseBasicParsing "$demoOrigin/").Headers
try {
    (Invoke-WebRequest -UseBasicParsing "$demoOrigin/docs" -ErrorAction Stop).StatusCode
} catch {
    [int]$_.Exception.Response.StatusCode
}
```

Expected results: live and ready are healthy, the dashboard returns security headers, and `/docs` is `404` in production. Open the dashboard, apply a filter, expand one anomaly, and download `report.json`.

## Rollback or removal

Because automatic deployment is off, a bad new commit is not published by itself. Redeploy a previously verified commit from Render's deploy history, or suspend/delete the single web service. No persistent production database or disk needs migration or cleanup.

## Known operational limits

- Free-service sleep and cold-start latency are expected.
- The service is one process with in-memory cache and rate limits.
- There is no uptime guarantee, autoscaling plan, alerting integration, or on-call response.
- The deployment uses fixed synthetic CSV data; it does not demonstrate live PostgreSQL.
- No deployment was performed as part of this milestone. The owner must verify the public URL and provider configuration after creation.
