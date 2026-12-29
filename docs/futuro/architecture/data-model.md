# Data Model and Data Governance

> **Modelo objetivo, no esquema implementado.** El esquema PostgreSQL actual está limitado a extensiones e ingesta documental. Las entidades clínicas, tenancy, identidad, auditoría y AI de este documento son propuestas para etapas futuras; consultar `db/init/` para el alcance real de la base.

## 1. Design principles

- Use a normalized relational clinical core.
- Preserve source-system provenance.
- Distinguish imported, authored, inferred and AI-generated information.
- Version clinically meaningful records and documents.
- Keep patient identity separate from organization-specific identifiers.
- Use controlled extensions for specialties.
- Keep large binary objects outside PostgreSQL in private object storage.
- Apply tenant scope to all organization-owned data.

## 2. Core domains and proposed entities

### Identity and tenancy
- User
- Organization
- OrganizationMembership
- Role
- Permission
- Session
- ServiceAccount

### Patient identity
- Patient
- PatientIdentifier
- PatientOrganizationLink
- PatientMatchCandidate
- Consent
- DataAccessPurpose

PatientIdentifier stores system, value, assigning authority and validity. A patient may have multiple identifiers from different EHRs. Matching must be explainable and ambiguous matches require human resolution.

### Clinical record
- Encounter
- ClinicalNote
- Condition
- Observation
- AllergyIntolerance
- MedicationStatement
- MedicationRequest (only if prescribing workflow is later approved)
- Procedure
- CarePlan
- DiagnosticReport
- ServiceRequest
- ClinicalDecision
- ClinicalDocument

Imported and locally authored resources must retain source type, source system, source identifier, author, timestamps, status and version.

### Imaging
- ImagingStudy
- ImagingSeries
- ImagingInstance
- ImageAsset
- ImageDerivative
- ImageAnnotation
- ImageAnalysisRequest
- ImageAnalysisResult
- ImagingModel
- ImagingModelVersion
- ImagingValidationProfile

Store object references, checksums, media type, dimensions, acquisition metadata, modality, body site, laterality, source device and patient/encounter link where available. Avoid duplicating DICOM metadata inconsistently; preserve original DICOM objects and use a controlled metadata index.

### Integration
- ExternalSystem
- IntegrationConnection
- IntegrationCredentialReference
- ResourceMapping
- SyncJob
- SyncCheckpoint
- IntegrationError
- ReconciliationTask

Credentials themselves belong in a secrets manager or encrypted credential vault, not ordinary application tables in plaintext.

### AI
- AIRequest
- AIResponse
- ModelProvider
- Model
- ModelVersion
- ModelDeployment
- PromptTemplateVersion
- AIUsageRecord
- SafetyCheck
- HumanReview

### Knowledge
- KnowledgeSource
- KnowledgeDocument
- KnowledgeDocumentVersion
- KnowledgeSection
- EvidenceRecord
- Citation
- KnowledgeCollection
- KnowledgeAccessPolicy
- EmbeddingRecord

KnowledgeCollection has scope CENTRAL or ORGANIZATION. ORGANIZATION records require organization_id and access policy. CENTRAL records require curation/publication status and licensing metadata.

### Audit and governance
- AuditEvent
- AccessEvent
- ConsentEvent
- DataExportEvent
- ModelChangeEvent
- ClinicalIncident
- RegulatoryArtifact

## 3. Provenance model

Every imported or AI-derived clinical datum should identify:
- Origin type: EHR, clinician, patient, device, AI, manual import.
- Source system and source resource identifier where applicable.
- Author or responsible actor where known.
- Created, observed, received and recorded timestamps as distinct fields when relevant.
- Status and verification state.
- Transformation history where material.

Never overwrite an external source fact with an AI inference. Display conflicting source values with provenance.

## 4. Specialty extensions

Use shared Patient, Encounter, Observation, Condition and ImagingStudy entities. Add specialty-specific tables or typed extension records only where needed.

Examples:
- OphthalmologyExam: laterality, visual acuity, intraocular pressure, anterior segment, fundus findings.
- OphthalmologyImagingMetadata: OCT/fundus-specific structured metadata.
- DermatologyLesion: anatomical site, laterality where relevant, lesion morphology, dimensions, evolution and clinical description.
- DermoscopyAssessment: structured dermoscopic features and reviewer.

Specialty extensions must reference a common encounter and patient context. Do not create duplicate patient or encounter tables per specialty.

## 5. Tenant isolation

- organization_id required for tenant-owned records.
- Composite foreign keys or equivalent safeguards where useful to prevent cross-tenant references.
- Tenant-aware repository/service APIs.
- PostgreSQL RLS considered as defense in depth.
- Tenant-scoped object storage paths and access policies.
- Tenant filters on vector and full-text retrieval.
- Tenant identity included in queue messages and cache keys.
- Cross-tenant isolation tests for every data domain.

## 6. Retention and deletion

Retention must be configurable by jurisdiction, customer contract and record category. Legal holds and clinical record retention requirements must be considered. Deletion workflows must propagate to replicas, derivatives, indexes and backups according to documented policy, while preserving legally required audit evidence.
