# Acceptance Tests — Initial Release

> **Estado:** criterios objetivo de aceptación, no pruebas que ya estén implementadas ni evidencia de que el producto los cumpla. Hoy la suite solo incluye verificaciones básicas de salud de la API; los dominios listados siguen pendientes salvo indicación explícita en el README.

## 1. Identity and tenancy
- A user from Organization A cannot read, update, export or infer the existence of Organization B records.
- Tenant isolation applies to database, API, object storage, vector search, full-text search, queues, caches and AI context.
- A user with membership in two organizations must select or establish the correct organization context.
- Revoked membership immediately prevents further access.

## 2. EHR integration
- Connector credentials are never exposed to browser clients or logs.
- Imported resources retain source system, source identifier, timestamps and status.
- Duplicate patient candidates are not automatically merged when matching is ambiguous.
- Connector retries are idempotent.
- External system outage does not corrupt local records.
- Write-back is disabled by default.
- Any approved write-back requires explicit user confirmation and creates an audit event.

## 3. Clinical data
- Imported, clinician-entered and AI-generated data are visibly distinguishable.
- Conflicting imported values preserve both provenance trails.
- Draft notes cannot be mistaken for signed notes.
- A signed/validated record is not silently overwritten.

## 4. Images
- Unsupported, malformed or oversized files are rejected safely.
- Original image bytes and checksum are preserved.
- Derivatives reference the original and record processing version.
- Image access requires patient and organization authorization.
- Image-to-patient association is confirmed before analysis.
- Poor-quality or unsupported images trigger an abstention state.
- AI analysis result records model, version, intended use, input reference, timestamp and review state.
- Unvalidated models cannot be activated for clinical use.

## 5. Medical knowledge
- Central and tenant-private sources are distinguished.
- Organization A cannot retrieve Organization B private content.
- Source version, licensing/provenance and publication date are available.
- Retrieval citations resolve to real indexed source sections.
- Fabricated or unresolvable citations fail validation.
- Semantic similarity is not presented as evidence certainty.

## 6. AI provider policy
- External calls are blocked when tenant policy or provider requirements are not met.
- BYOK secrets are encrypted and redacted.
- Local model routing works without external transfer when configured.
- AI requests record provider/model/version and policy decision.
- No model output is automatically stored as a confirmed diagnosis.

## 7. Human review and clinical safety
- Clinician can accept, edit or reject AI output.
- Review action, user and timestamp are audited.
- AI uncertainty and limitations are visible.
- Unvalidated research outputs are clearly labeled and cannot be used as approved clinical recommendations.
- Model can be disabled and rolled back.

## 8. Deployment and recovery
- Clean environment can be deployed from versioned instructions.
- Database backup can be restored.
- Object storage recovery is tested.
- Private deployment does not require permanent Medicia IA remote access.
- Hybrid data flows match documented policy.

## 9. Pilot release gate
A clinical pilot is blocked until security, privacy, integration, specialty workflow, clinical validation and regulatory reviews have approved the specific intended use and deployment.
