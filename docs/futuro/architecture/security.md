# Security, Privacy and Tenant Isolation

> **Controles objetivo, no certificación del estado actual.** El MVP local restringe los registros clínicos a datos sintéticos y configura procesamiento bibliográfico local. Aún no implementa autenticación, permisos por paciente/organización, aislamiento multi-tenant, auditoría clínica, cifrado de producción ni gateway de política externa. No usar con datos de pacientes.

## 1. Security objectives

Protect confidentiality, integrity and availability of clinical and personal data across SaaS, private and hybrid deployments.

## 2. Threat model

Consider at minimum:
- Cross-tenant data exposure.
- Unauthorized patient access within a tenant.
- Compromised clinician or administrator account.
- Stolen API credentials.
- Malicious or malformed uploaded files.
- Prompt injection embedded in documents or images metadata.
- Data leakage through model providers.
- Insecure logs, caches, queues or backups.
- Connector compromise and overbroad EHR scopes.
- Supply-chain vulnerabilities.
- Insider misuse.
- Re-identification of supposedly de-identified data.

## 3. Required controls

- TLS for all network traffic.
- Encryption at rest for databases, object storage and backups.
- MFA for privileged users and configurable clinical MFA policy.
- Least-privilege RBAC plus patient/context authorization.
- Server-side authorization on every operation.
- Tenant-aware database access and optional PostgreSQL RLS defense in depth.
- Tenant-scoped storage and retrieval.
- Secrets manager or encrypted credential vault.
- Key rotation and access logging.
- Secure upload validation, malware scanning and content-type verification.
- Rate limiting and abuse detection.
- CSRF, XSS, SSRF, injection and API security controls.
- Dependency and container scanning.
- Structured logs with PHI redaction.
- Tamper-evident audit storage.
- Backup encryption and tested restoration.
- Incident response and breach notification procedures.

## 4. AI privacy gateway

Before every external model call:
1. Classify the data.
2. Determine whether identifiable or sensitive clinical data is present.
3. Check organization policy and consent/legal basis where applicable.
4. Check provider contract, region, retention and training terms.
5. Apply minimum-necessary context and pseudonymization where appropriate.
6. Block the request if policy is not satisfied.
7. Record provider, data category, policy decision and request metadata without logging unnecessary clinical content.

No clinical data may be sent to external providers merely because a tenant has configured an API key.

## 5. EHR connector security

- Store credentials outside source control.
- Use least-privilege scopes.
- Support credential rotation and revocation.
- Validate certificates and endpoint identity.
- Use allowlists where practical.
- Protect against SSRF and malicious connector URLs.
- Separate inbound and outbound permissions.
- Keep write-back disabled by default.
- Audit all synchronization and export actions.

## 6. Tenant isolation test matrix

Test isolation across:
- API endpoints.
- ORM/repository queries.
- Database constraints/RLS.
- Object storage.
- Image thumbnails and derivatives.
- Vector search and full-text search.
- Queue messages and workers.
- Cache keys.
- Exports and reports.
- AI context assembly.
- Logs and support tools.
- Backups and restore procedures.

## 7. Privacy governance

Define data inventory, purpose, lawful basis, consent where required, retention, data-subject rights, processors, international transfers, incident handling and deletion workflows per jurisdiction. Complete a privacy impact assessment before processing production patient data.
