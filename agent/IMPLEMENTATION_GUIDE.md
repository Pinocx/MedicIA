# OpenCode Implementation Guide — Medicia IA

## Source of truth
- `docs/PRD.md`
- `docs/architecture/`
- `docs/specialties/`
- `docs/backlog.md`
- `docs/acceptance-tests.md`
- `docs/decisions/ADR/`

`docs/adr/0001-mvp-python-fastapi.md` is the current MVP stack decision and supersedes the older Symfony baseline in `docs/decisions/ADR/0001-product-and-architecture-baseline.md`. The PRD and architecture/specialty documents describe product goals; read their status notes and do not infer implementation from them. Current implemented scope is summarized in `README.md` and `docs/implementation/roadmap.md`.

If documents conflict, follow the newest accepted ADR for technical decisions, preserve the PRD as product intent, and report any unresolved conflict. Do not silently treat an aspirational requirement as implemented.

## Working rules
1. Work in small, reviewable increments.
2. Inspect the repository and current environment before changing files.
3. Do not assume a framework, package or version is installed.
4. Validate current compatibility for the approved Python/FastAPI MVP, PostgreSQL and Docker dependencies. Do not introduce Symfony without a new ADR.
5. Record architectural changes as ADRs.
6. Update backlog and tests with each implemented story.
7. Prefer simple modular architecture over premature microservices.
8. Keep the current MVP in Python/FastAPI. Do not introduce Symfony without a new ADR.
9. Keep Python responsible for AI, ingestion and image-processing workloads.
10. Do not allow AI services unrestricted access to the clinical database.
11. Enforce tenant and patient authorization server-side.
12. Use synthetic clinical data only in development and automated tests. Bibliography originals may be real only under the local-processing and rights-review rules in `CLAUDE.md` and ADR-0002.
13. Never commit secrets, real patient data, licensed documents or production indexes.
14. Do not call external AI providers with clinical data until provider policy is implemented and approved.
15. Do not enable unvalidated image models for clinical use.
16. Keep EHR write-back disabled unless a specific story and approval explicitly authorize it.
17. Preserve source provenance and distinguish imported facts from AI inferences.
18. Use migrations and automated tests for schema changes.
19. Run relevant tests, linting and static analysis before declaring a task complete.
20. Report incomplete work and known risks honestly.

## Clinical safety rules
- No autonomous diagnosis, prescription or treatment.
- No AI result is a confirmed diagnosis by default.
- Model output must include version and intended-use metadata.
- Image analysis must abstain on unsupported or poor-quality inputs.
- Clinical activation requires documented validation and regulatory review.
- Clinician review must be explicit and auditable.

## Implementation workflow
For each backlog story:
1. Read the story and dependencies.
2. Identify impacted architecture documents.
3. Propose a short implementation plan.
4. Implement the smallest complete vertical slice.
5. Add unit, integration, security and acceptance tests as relevant.
6. Run tests and report results.
7. Update documentation and backlog status.
8. Identify unresolved decisions and create ADR proposals.

## Completion report
For every task report:
- Story ID.
- Files changed.
- Design decisions.
- Tests executed and results.
- Security/tenant implications.
- Clinical safety implications.
- Remaining work.
