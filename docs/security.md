# Public demo security model

This is a read-only portfolio demonstration over fixed, synthetic data. It is not a payment processor, fraud decision system, account portal, or multi-tenant product. The controls below reduce the risk of exposing a small public demo; they do not turn it into a production financial service.

## Trust boundaries

```text
untrusted browser/request
        |
        v
host, origin, method, size, and rate controls
        |
        v
typed FastAPI query validation -> immutable transaction snapshot
        |                              |
        v                              v
sanitized responses              bounded report cache
        |                              |
        +-------- existing analytics engine --------+
                             |
                             v
                 JSON/CSV response with size limit
```

The public client is untrusted. Environment variables and the bundled seed-42 CSV are server-side configuration. The analytics snapshot is immutable after startup. There are no write endpoints, uploads, accounts, sessions, cookies, or administrative actions.

## Threats and controls

| Threat | Current control |
| --- | --- |
| Malformed or surprising parameters | Typed query parsing, field length bounds, enum checks, date-range validation, and raw rejected values omitted from errors. |
| Resource exhaustion | Fixed 1,000-row production dataset, 2,048-byte query limit, 16 KiB declared request-body limit, streamed request bodies rejected, page size capped at 100, bounded 128-entry report cache, response-size cap, and process-local rate limits. |
| Repeated expensive exports | A separate lower export rate limit and a 5 MB response limit. |
| Cross-origin browser use | Same-origin by default, explicit origin rejection, optional exact CORS allow-list, and no credentialed CORS. |
| Host-header abuse | Explicit production `TIP_ALLOWED_HOSTS` enforced by trusted-host middleware; unrestricted `*` is rejected. |
| Cross-site embedding or script injection | Strict Content Security Policy, frame denial, MIME sniffing prevention, restrictive referrer/permissions policies, and no inline scripts or styles. |
| Internal detail or credential disclosure | Global generic 500 response, categorized expected errors, safe source labels, minimal health payloads, request IDs, and allow-listed structured log fields. Database URLs and request headers are never logged. |
| Accidental debug exposure | Production configuration rejects debug mode and disables OpenAPI, Swagger UI, and ReDoc. |
| Partial or unsafe configuration | Startup validation rejects missing production hosts, arbitrary production CSV paths, invalid origins, invalid bounds, and command-line source overrides in production. Readiness stays unhealthy if the source cannot load. |
| Unsafe reverse-proxy assumptions | Application-level forwarded-header trust remains off in the public profile. TLS termination is a documented hosting boundary, but a forwarded address is not treated as an authenticated user identity. |
| Dependency, secret, or release regression | CI runs offline, PostgreSQL, and real-browser jobs; the repository hygiene scanner rejects common secret and generated-artifact patterns; release contracts test the Render and CI configuration; Dependabot proposes bounded monthly Python and Actions updates for review. |

## Deterministic limits

The checked-in production profile uses these limits:

- 120 general API requests per observed connection identity per 60 seconds;
- 10 export requests per observed connection identity per 60 seconds;
- 100 rows per customer, merchant, or anomaly page;
- 2,048 bytes of query string, 16 KiB declared request body, and 5 MB per export;
- 128 cached filter-specific reports and 4,096 bounded rate-limit identities.

Only `GET`, `HEAD`, and `OPTIONS` are accepted. The limiter returns `429`, `Retry-After`, and remaining-limit metadata. Cache and rate-limit state are local to one process and intentionally not shared infrastructure.

## Logs and health

Every request receives an `X-Request-ID`. A valid caller-provided ID may be propagated; otherwise a random opaque ID is generated. Each request produces one JSON log line containing only timestamp, request ID, method, route template, status, duration, source type, and optional cache outcome/error category. It never includes query values, bodies, headers, transaction records, filesystem paths, or connection URLs.

- `GET /health/live` confirms the Python process can answer and returns only status, application version, and build label.
- `GET /health/ready` confirms the configured snapshot loaded and adds only its source type.
- `GET /api/health` is a compatibility alias for readiness.

Health responses intentionally omit row counts, paths, cache internals, hosts, and credentials.

## Important limitations

- Rate limiting is best-effort, in memory, and per process. It is not a substitute for an edge firewall or distributed limiter.
- Behind a managed proxy, the observed connection identity might represent an upstream rather than one person. Limits are therefore a coarse resource guard, not an identity or fairness control. A different host topology needs its own proxy review.
- The demo has no authentication because it exposes only synthetic, read-only material. Do not add sensitive data behind this model.
- Render terminates TLS; the app emits HSTS in production but does not manage certificates itself.
- The fixed CSV is generated during the build and lives in process memory. It is not refreshed while the service runs.
- CI catches known regression classes, but no scanner proves that software is vulnerability-free.
- Anomaly flags are explainable review signals, never proof of fraud or an automated adverse decision.

If real users, personal data, writes, uploads, or case-management actions are introduced, stop and redesign authentication, authorization, auditability, retention, abuse protection, privacy, and operational response before deployment.
