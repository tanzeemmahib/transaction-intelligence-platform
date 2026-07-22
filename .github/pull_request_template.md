## What changed

Describe the focused change and the problem it solves.

## Validation

List the exact checks run and their results. State clearly if PostgreSQL or browser checks were unavailable.

## Safety checklist

- [ ] The change uses synthetic data only.
- [ ] No secret, credential, private URL, local home path, generated CSV/report, cache, or environment file is included.
- [ ] Money remains integer cents internally and timestamps remain timezone-aware.
- [ ] Financial/anomaly logic is tested in the domain layer rather than duplicated in presentation code.
- [ ] Documentation and limitations are accurate; anomaly signals are not described as fraud conclusions.
- [ ] `git diff --check` and the repository hygiene scan pass.
