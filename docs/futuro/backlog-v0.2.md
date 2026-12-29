# Medicia IA — Initial Product Backlog

**Version:** 0.2  
**Priorities:** P0 = foundation/blocker; P1 = first clinical workflows; P2 = AI/knowledge; P3 = specialty and imaging AI; P4 = expansion.

> **Estado:** este backlog es trabajo por hacer, no un registro de entregas. El repositorio solo cubre parte de la base local y el inicio de ingesta PDF (API de salud, Compose/PostgreSQL/MinIO, inventario, registro y OCR local). Ninguna historia debe considerarse completa por existir documentación o infraestructura parcial; validar código y criterios de aceptación antes de cerrar cada historia. La decisión de stack actual es FastAPI para el MVP (ADR `docs/adr/0001-mvp-python-fastapi.md`), por lo que MED-003/Symfony requiere refinamiento antes de tratarlo como trabajo vigente.

## Epic A — Architecture and platform foundation

| ID | Story / Deliverable | Priority | Acceptance summary |
|---|---|---:|---|
| MED-001 | Initialize repository and engineering conventions | P0 | Structure, README, linting and contribution rules exist |
| MED-002 | Create Docker Compose development environment | P0 | App, DB, queue and storage start reproducibly |
| MED-003 | Bootstrap Symfony backend | P0 | Health endpoint and test suite work |
| MED-004 | Bootstrap Python AI service | P0 | Health endpoint and typed API contract work |
| MED-005 | Configure PostgreSQL and migrations | P0 | Versioned migrations and test DB work |
| MED-006 | Configure object storage abstraction | P0 | Private upload/download with authorization |
| MED-007 | Define tenant and organization model | P0 | Organization membership and scope enforced |
| MED-008 | Implement authentication, RBAC and MFA-ready design | P0 | Server-side permission tests pass |
| MED-009 | Implement audit event foundation | P0 | Security and clinical events are traceable |
| MED-010 | Define secrets and configuration management | P0 | No secrets committed or exposed to clients |

## Epic B — EHR integration-first foundation

| ID | Story / Deliverable | Priority | Acceptance summary |
|---|---|---:|---|
| MED-011 | Define connector framework and contracts | P0 | Connector lifecycle and capabilities documented |
| MED-012 | Implement FHIR client foundation | P0 | Sandbox connection and scoped read work |
| MED-013 | Implement external identifier mapping | P0 | Source identifiers and assigning authority preserved |
| MED-014 | Implement patient matching workflow | P0 | Ambiguous matches require human resolution |
| MED-015 | Import patient and encounter context | P1 | Imported facts preserve provenance |
| MED-016 | Import observations, conditions, allergies and medications | P1 | Mapping and validation tests pass |
| MED-017 | Implement synchronization jobs and retries | P1 | Idempotent retries and error queue work |
| MED-018 | Build integration monitoring and reconciliation UI/API | P1 | Operators can inspect and resolve errors |
| MED-019 | Define read-only default and guarded write-back | P0 | No write-back without explicit authorization |
| MED-020 | Assess first Peruvian EHR integration partner | P1 | Vendor/API capabilities and sandbox documented |

## Epic C — Clinical core

| ID | Story / Deliverable | Priority | Acceptance summary |
|---|---|---:|---|
| MED-021 | Patient context and longitudinal view | P1 | Authorized data from sources is distinguishable |
| MED-022 | Clinical encounter model | P1 | Encounter linked to patient and practitioner |
| MED-023 | Clinical notes and versioning | P1 | Draft, reviewed and signed states supported |
| MED-024 | Medical history, allergies and medications | P1 | Provenance and status preserved |
| MED-025 | Consent and purpose-of-use records | P0 | Access/processing policy can be enforced |
| MED-026 | Clinical document management | P1 | Private storage and version history work |
| MED-027 | Clinical observations and laboratory results | P1 | Units, ranges, source and timestamps preserved |

## Epic D — AI gateway and knowledge

| ID | Story / Deliverable | Priority | Acceptance summary |
|---|---|---:|---|
| MED-028 | AI provider abstraction and model registry | P2 | Provider-independent contract works |
| MED-029 | BYOK credential handling | P2 | Secrets encrypted and never returned to client |
| MED-030 | Local model adapter | P2 | Approved local endpoint can be configured |
| MED-031 | External provider policy gateway | P0 | Sensitive data blocked unless policy allows |
| MED-032 | Central knowledge source catalog | P2 | Provenance, licensing and version recorded |
| MED-033 | Tenant-private knowledge collections | P2 | Cross-tenant retrieval tests pass |
| MED-034 | Medical document ingestion pipeline | P2 | Original, normalized and indexed layers separated |
| MED-035 | Hybrid full-text/vector retrieval | P2 | Search returns source references |
| MED-036 | Hierarchical STAIR retrieval | P2 | Parent/child context and source lineage preserved |
| MED-037 | Evidence metadata and quality assessment | P2 | Evidence attributes visible; similarity not called certainty |
| MED-038 | Citation verification and answer traceability | P2 | No fabricated citation accepted |
| MED-039 | Clinical context assembly | P2 | Only authorized minimum-necessary context included |
| MED-040 | Clinical assistant draft workflow | P2 | AI output requires professional review |

## Epic E — Image management and AI

| ID | Story / Deliverable | Priority | Acceptance summary |
|---|---|---:|---|
| MED-041 | Image ingestion and validation | P1 | Supported files validated and linked to patient/encounter |
| MED-042 | Private image/object storage | P1 | Original images protected and access-controlled |
| MED-043 | Image metadata and derivatives | P1 | Original/derivative lineage preserved |
| MED-044 | DICOM service evaluation and integration | P1 | Decision recorded; supported workflow tested |
| MED-045 | Imaging study/series/instance data model | P1 | DICOM hierarchy represented without loss of source |
| MED-046 | Image analysis job orchestration | P1 | Jobs traceable, retryable and cancellable |
| MED-047 | Imaging model registry and versioning | P0 | Intended use and status recorded |
| MED-048 | Image quality and unsupported-input checks | P1 | Invalid/poor inputs trigger abstention |
| MED-049 | Dermatology image workflow | P1 | Clinical and dermoscopy images linked to lesions |
| MED-050 | Ophthalmology image workflow | P1 | Fundus/OCT studies linked to encounters |
| MED-051 | Dermatology AI evaluation pipeline | P3 | Dataset, metrics and specialist review documented |
| MED-052 | Ophthalmology AI evaluation pipeline | P3 | Dataset, metrics and specialist review documented |
| MED-053 | Clinical activation gate per model/indication | P0 | Unvalidated model cannot be used clinically |
| MED-054 | Human review of image AI outputs | P1 | Accept/edit/reject and audit work |

## Epic F — Specialty clinical workflows

| ID | Story / Deliverable | Priority | Acceptance summary |
|---|---|---:|---|
| MED-055 | Ophthalmology clinical templates | P1 | Laterality and specialty fields validated |
| MED-056 | Ophthalmology measurements | P1 | Visual acuity and IOP record method/device |
| MED-057 | OCT/fundus longitudinal comparison | P1 | Date, eye and source visible |
| MED-058 | Dermatology clinical templates | P1 | Lesion and anatomical location structured |
| MED-059 | Lesion registry and follow-up | P1 | Lesion history and image sequence available |
| MED-060 | Dermatology dermoscopy workflow | P1 | Dermoscopy modality and metadata retained |

## Epic G — Safety, security and release

| ID | Story / Deliverable | Priority | Acceptance summary |
|---|---|---:|---|
| MED-061 | Tenant isolation test suite | P0 | Cross-tenant tests cover DB, storage, search and AI |
| MED-062 | Security threat model and privacy assessment | P0 | Risks and mitigations documented |
| MED-063 | Synthetic clinical fixtures | P0 | No real patient data in tests |
| MED-064 | Clinical AI evaluation framework | P0 | Metrics and datasets versioned |
| MED-065 | Clinical incident and model rollback workflow | P0 | Model can be disabled quickly |
| MED-066 | Backup/restore and disaster recovery tests | P0 | Recovery procedure demonstrated |
| MED-067 | Pilot readiness review | P0 | Security, privacy, clinical and regulatory gates passed |

## Epic H — Deployment and commercial operations

| ID | Story / Deliverable | Priority | Acceptance summary |
|---|---|---:|---|
| MED-068 | Private deployment packaging | P2 | Reproducible versioned deployment |
| MED-069 | SaaS organization administration | P2 | Tenant provisioning and lifecycle |
| MED-070 | Hybrid deployment policy | P2 | Data-flow boundaries documented and enforced |
| MED-071 | Subscription and usage metering | P4 | Usage by tenant/provider/task |
| MED-072 | Internationalization foundation | P3 | Locale and terminology strategy supported |

## Backlog governance

- Do not implement a story without acceptance criteria and tests.
- Add dependencies and estimates during refinement.
- Keep clinical validation tasks separate from software implementation.
- A P0 priority does not imply every feature must be completed before any prototype; it identifies a safety or architectural dependency.
- Record scope changes and technology changes as ADRs.
