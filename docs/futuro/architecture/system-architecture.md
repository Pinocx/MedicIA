# System Architecture

> **Arquitectura objetivo.** El sistema actual es un MVP de ingesta local con FastAPI, PostgreSQL/pgvector y MinIO. No hay todavía los componentes clínicos, de integración, IA ni imagen descritos aquí. Para el stack vigente del MVP, consultar `docs/adr/0001-mvp-python-fastapi.md`; la sección Symfony de abajo es una propuesta de plataforma futura, no una descripción del código actual.

## 1. Architecture goals

- Support SaaS and private deployment from one codebase.
- Integrate with existing EHR/HIS systems before attempting to replace them.
- Separate business workflows, clinical data, knowledge retrieval and AI inference.
- Support multimodal clinical workflows, including images, from the first release.
- Enforce tenant boundaries across databases, storage, search, queues and model calls.
- Keep the initial deployment operationally simple.

## 2. Logical components

### Future application core — Symfony (proposed, not implemented)
Owns authentication, authorization, organizations, patient identity, encounter workflows, clinical records authored in Medicia IA, integration configuration, consent, audit, subscriptions and API orchestration.

### Integration hub
Owns connector lifecycle, credentials references, source-system mappings, inbound/outbound transformations, synchronization state, retries, reconciliation and connector-specific audit.

### AI gateway — Python
Provides provider abstraction, model routing, prompt/version management, data classification checks, external/local provider adapters, token/cost metering and inference traceability.

### Clinical AI services — Python
Separate bounded services/modules for clinical text extraction, RAG/STAIR, image inference orchestration, result normalization and evaluation. Do not create a microservice for every feature prematurely.

### Medical knowledge service
Manages central curated knowledge and tenant-private collections. Enforces authorization filters before retrieval and before model context assembly.

### Imaging service
Manages image ingestion, metadata, DICOM workflows, derivatives, inference jobs and image-analysis provenance. Evaluate Orthanc or another DICOMweb-compatible server; do not assume object storage alone is a complete PACS.

### Data infrastructure
PostgreSQL for transactional data; pgvector and full-text search for retrieval; S3-compatible storage for documents and images; asynchronous queue for long-running work.

## 3. Main request flows

### Clinical context from EHR
1. Authorized user opens a patient context.
2. Symfony checks organization, role, patient and purpose permissions.
3. Integration hub retrieves permitted data from the configured EHR.
4. Connector validates and maps source data.
5. Data is stored as imported/source-attributed information or presented through a controlled federated view.
6. Conflicts and uncertain patient matches are surfaced, not silently merged.
7. Audit event records access and synchronization.

### AI clinical analysis
1. User selects a patient/encounter and submits a clinical task.
2. Symfony authorizes the request and creates an AI request record.
3. Context assembler retrieves only permitted patient facts.
4. Knowledge service retrieves central and/or organization-private evidence using access filters.
5. AI gateway evaluates data classification and provider policy.
6. Approved text or image model is invoked.
7. Output is normalized with model/version/source metadata.
8. Safety checks and uncertainty presentation are applied.
9. Clinician reviews, edits, accepts or rejects.
10. Only explicitly approved content is written to the clinical record or external EHR.

### Image analysis
1. Image is uploaded or received through an authorized connector.
2. File validation, malware scanning, metadata extraction and patient association occur.
3. Original is stored immutably or with object-lock controls where available.
4. A derivative is generated only when required and linked to the original.
5. User selects a supported, validated analysis workflow.
6. Inference service checks modality, quality, model status, intended use and tenant policy.
7. Model inference runs locally or through an approved provider.
8. Result is stored with model version, input reference, timestamp, limitations and validation status.
9. Clinician reviews the result.
10. Approved findings may be attached to a note; original image remains unchanged.

## 4. Tenancy boundaries

Every tenant-owned record must carry an organization scope or have an explicit, reviewed reason not to. Enforce tenant scope in application services, database queries, storage paths/policies, search filters, queue payloads, caches, logs and model context assembly.

Use PostgreSQL row-level security as defense in depth where practical, not as a replacement for application authorization. Test cross-tenant access systematically.

Central knowledge is globally readable only according to publication/licensing policy. Tenant-private knowledge is never globally indexed or shared.

## 5. Deployment topology

### SaaS
Shared application services with strict logical tenant isolation. Database schema strategy must be selected by ADR after threat modelling and operational assessment. Storage objects and vector records must carry tenant scope.

### Private
Same versioned application components deployed in the customer environment. Customer controls database, object storage and local model infrastructure. External connectivity is configurable and may be disabled.

### Hybrid
Explicitly define which data and processing remain in the customer environment. Do not route identifiable clinical data to SaaS services by default. Each hybrid data flow requires a documented data-processing and threat assessment.

## 6. Resilience and operations

- Queue retries with dead-letter handling.
- Idempotent connector and ingestion jobs.
- Correlation IDs across Symfony, Python and integrations.
- Structured logs with sensitive fields redacted.
- Metrics for latency, failures, queue depth and model usage.
- Health/readiness checks.
- Backup and restore procedures.
- Versioned migrations and deployment artifacts.
- Model disable/rollback mechanism.

## 7. Architecture constraints

- No direct browser-to-model-provider calls.
- No secrets in source control or client code.
- No uncontrolled direct database access from AI services.
- No automatic external EHR write-back.
- No cross-tenant retrieval.
- No unvalidated model activated for clinical decision support.
- No real patient data in development fixtures.
