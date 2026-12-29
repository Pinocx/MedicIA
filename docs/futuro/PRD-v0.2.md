# Medicia IA — Product Requirements Document

**Version:** 0.2  
**Date:** 2026-11-04  
**Status:** Initial product definition  
**Product:** Medicia IA — Clinical Intelligence, Medical Knowledge & Decision Support Platform

> **Estado del documento:** visión y requisitos objetivo; no representa funcionalidades ya disponibles. El código actual es un MVP técnico de ingesta local descrito en `README.md`. La decisión técnica vigente para el MVP está en `docs/adr/0001-mvp-python-fastapi.md` y prevalece sobre propuestas previas en este PRD.

## 1. Product vision

Medicia IA is a modular platform for healthcare professionals that connects to existing electronic health record (EHR) systems, organizes clinical context, supports evidence-based clinical reasoning, manages medical images, and provides AI-assisted analysis and documentation.

The initial market is Peru. The initial specialties are Ophthalmology and Dermatology. The architecture must support additional specialties and international expansion without redesigning the clinical core.

The platform will be available as:
- Multi-tenant SaaS.
- Customer-controlled private deployment.
- Hybrid deployments where approved components are split between customer infrastructure and Medicia IA services.

Medicia IA is a clinical decision-support platform. It does not replace professional judgment and must not autonomously diagnose, prescribe, or determine treatment.

## 2. Approved product decisions

| Topic | Decision |
|---|---|
| Initial market | Peru; international expansion later |
| Initial users | Physicians and medical specialists |
| Initial specialties | Ophthalmology and Dermatology |
| Product scope | Integrated clinical platform |
| Deployment | SaaS and private deployment |
| Medical images | Image management and AI image-analysis workflows included from the first release |
| EHR strategy | Prioritize integration with existing EHR/HIS systems; do not require replacement |
| Knowledge | Central Medicia IA repository plus organization-private knowledge sources |
| AI models | External providers and locally hosted models |
| Backend MVP vigente | Python 3.12+ / FastAPI (ADR-0001, 2026-12-11) |
| Backend de plataforma a futuro | Symfony/PHP fue una propuesta inicial; requiere ADR nuevo para adoptarse |
| AI and ingestion services | Python 3.12+; alcance futuro sujeto a implementación |
| Data | PostgreSQL + pgvector; private object storage |
| Initial orchestration | Docker Compose |

## 3. Product objectives

1. Reduce administrative and documentation burden for clinicians.
2. Bring relevant patient context from existing clinical systems into a controlled workflow.
3. Support differential diagnosis and clinical reasoning with traceable evidence.
4. Provide specialty-specific image management and validated image-analysis capabilities.
5. Support ophthalmology and dermatology workflows first.
6. Provide a central medical knowledge repository and isolated organization-specific knowledge spaces.
7. Support external and local AI models through a provider-neutral gateway.
8. Preserve clinician oversight, patient privacy, auditability, and regulatory traceability.
9. Offer SaaS and private deployment using the same application core.

## 4. Users and roles

- Platform Administrator.
- Organization Administrator.
- Medical Director / Clinical Safety Officer.
- Physician.
- Medical Specialist.
- Clinical Assistant, with limited permissions.
- Auditor / Compliance Reviewer.
- Integration Administrator.

Authorization must be enforced server-side and scoped by organization, patient, purpose, role, and operation. Membership in an organization must never grant access to another organization's private records.

## 5. Core product modules

1. Identity and Access Management.
2. Organizations, Memberships and Subscription Management.
3. EHR/HIS Integration Hub.
4. Patient Context and Clinical Record Aggregation.
5. Clinical Encounters and Notes.
6. Clinical Data and Laboratory Analysis.
7. Medical Image Management.
8. AI Image Analysis.
9. Clinical AI Assistant and Differential Diagnosis Support.
10. Medication Intelligence.
11. Clinical Documentation.
12. Central Medical Knowledge Repository.
13. Organization-Private Knowledge Spaces.
14. RAG and Hierarchical STAIR Retrieval.
15. Specialty Engines: Ophthalmology and Dermatology.
16. Audit, Consent, Privacy and Clinical Safety.
17. SaaS and Private Deployment Administration.

## 6. EHR integration-first requirements

Medicia IA must prioritize integration with existing EHR/HIS systems.

### 6.1 Integration capabilities
- Discover and configure external systems per organization.
- Support HL7 FHIR APIs and selected FHIR profiles.
- Provide adapters for HL7 v2 and vendor-specific APIs where justified.
- Support secure document exchange and structured clinical data import.
- Map external patient, encounter, observation, condition, medication, allergy, procedure and document identifiers.
- Maintain source-system provenance and synchronization timestamps.
- Detect duplicates and identity conflicts; never silently merge patients.
- Provide synchronization status, retries, error queues and reconciliation tools.
- Support read-only integration as the default initial mode.
- Allow write-back only through explicit, authorized, auditable workflows.

### 6.2 Patient identity
- Maintain a Medicia IA internal patient identifier.
- Preserve identifiers from each connected source system.
- Use controlled patient matching with human resolution for ambiguous matches.
- Never assume two records represent the same patient based only on name or approximate demographic similarity.

### 6.3 Integration safety
- Imported information must retain source, author when available, timestamp, status and original identifier.
- Conflicting values must be displayed with provenance rather than silently overwritten.
- External system outages must not corrupt local records.
- Each connector must have explicit scopes, credentials, data-flow documentation and tests.

## 7. Clinical records and encounters

Medicia IA may maintain a longitudinal clinical context and its own encounter artifacts, but must not force organizations to replace their EHR.

Capabilities:
- Patient identity and demographics necessary for care.
- Medical, family and social history where relevant.
- Allergies and medications.
- Conditions and procedures.
- Encounters and clinical notes.
- Observations and vital signs.
- Laboratory results.
- Care plans and referrals.
- Consent and authorization records.
- Imported documents and reports.
- Medical images and imaging studies.

Each data item must preserve provenance, author, timestamps, source system, status and version where applicable. Imported data must be distinguishable from information authored in Medicia IA.

## 8. Medical image management — first release

Image management is part of the first release, not a later optional module.

### 8.1 Supported image types
- Dermatology clinical photographs.
- Dermatoscopy images.
- Ophthalmology fundus photographs.
- OCT images and reports.
- Other ophthalmic imaging formats where supported.
- DICOM objects and DICOM studies.
- Associated reports and structured measurements.

### 8.2 Image workflow
- Upload or receive images through an authorized integration.
- Validate file type, size, integrity and metadata.
- Associate the image with the correct patient and encounter.
- Preserve the original image and relevant metadata.
- Store derivatives separately from originals.
- Record acquisition device and parameters when available.
- Apply access controls and retention policies.
- Support image review and longitudinal comparison.
- Record AI analysis requests, outputs, model versions and reviewer decisions.

### 8.3 AI image analysis
The first release must include the technical and user workflow for AI image analysis in both initial specialties. Clinical activation is conditional on indication-specific validation and regulatory approval where required.

Examples of intended evaluation areas:
- Dermatology: lesion characterization and risk-support workflows using clinical and dermoscopic images.
- Ophthalmology: fundus and OCT analysis workflows for explicitly defined conditions.

For every enabled model, document intended use, target population, input requirements, exclusions, performance evidence, limitations, version, operating threshold, monitoring and escalation procedure.

The system must not infer that a lesion is benign or that a patient is disease-free solely because an AI model returns a low-risk result. An AI result must not delay urgent referral or professional examination.

## 9. AI clinical assistant

The assistant may:
- Summarize authorized patient context.
- Identify missing or conflicting information.
- Analyze symptoms and clinical observations.
- Generate differential diagnoses for professional review.
- Retrieve relevant guidelines and scientific evidence.
- Explain supporting and contradicting findings.
- Suggest questions or investigations for clinician consideration.
- Draft clinical notes and reports.
- Summarize image-analysis outputs with clear provenance.

Responses must separate:
1. Source-record facts.
2. Information entered by the clinician.
3. AI-generated inferences.
4. External evidence.
5. Recommendations awaiting review.

The assistant must abstain when information or evidence is insufficient and must surface urgent warning signs according to validated workflows.

## 10. Specialty requirements

### 10.1 Ophthalmology
- Ophthalmological history and examination templates.
- Visual acuity per eye.
- Intraocular pressure.
- Anterior segment and fundus findings.
- Fundus photography.
- OCT studies and reports.
- Visual field results.
- Longitudinal comparison.
- Differential-diagnosis support.
- Image-analysis workflows for validated indications.

Initial conditions for evaluation: glaucoma, cataract, diabetic retinopathy, age-related macular degeneration, conjunctivitis, refractive errors and retinal detachment.

### 10.2 Dermatology
- Dermatological history and examination templates.
- Lesion registry with anatomical location and structured characteristics.
- Standardized clinical photography.
- Dermoscopy image management.
- Longitudinal lesion comparison.
- Differential-diagnosis support.
- Image-analysis workflows for validated indications.
- Escalation pathways for suspicious lesions.

Initial conditions for evaluation: melanoma, basal cell carcinoma, squamous cell carcinoma, actinic keratosis, psoriasis, atopic dermatitis, acne, rosacea and skin infections.

## 11. Medical knowledge architecture

The knowledge layer has two logically separate scopes:

### 11.1 Central Medicia IA repository
- Curated guidelines and protocols.
- Scientific literature and systematic reviews.
- Pharmacological references.
- Specialty taxonomies and classifications.
- Source metadata, publication/version dates and licensing.
- Editorial review and evidence-quality metadata.

### 11.2 Organization-private knowledge spaces
- Organization protocols.
- Internal clinical pathways.
- Approved local documents.
- Internal forms and reference materials.
- Organization-specific instructions and terminology.

Private sources must be tenant-isolated. They must not become available to other organizations or be used to train shared models by default.

Retrieval must enforce access permissions before content is passed to an AI model. Central and private evidence must be distinguishable in the answer.

## 12. RAG and STAIR

The platform will implement:
- Full-text search.
- Vector retrieval.
- Metadata filtering.
- Hybrid retrieval.
- Hierarchical STAIR retrieval.
- Evidence ranking and applicability assessment.
- Citation and source verification.
- Version-aware retrieval.

Evidence ranking must consider methodology, population, specialty, clinical question, publication/update date, geography, guideline status and applicability. Semantic similarity alone is not a measure of evidence quality.

## 13. AI provider and model architecture

Support:
- External commercial model APIs.
- Customer BYOK credentials.
- Medicia IA-managed model services.
- Locally hosted models.
- Multimodal models.
- Separately governed image-analysis models.

A model gateway must apply tenant policy, data classification, approved provider, permitted region, retention terms, task suitability and cost controls before dispatch.

Clinical data must not be sent to an external provider until the provider, contract, data-processing terms, retention, training policy, security and transfer mechanism have been approved for the relevant deployment and jurisdiction.

## 14. Data architecture

Core domains:
- Identity and organization.
- Patient and patient identifiers.
- Consent and authorization.
- Encounter and clinical observations.
- Conditions, allergies, medications and procedures.
- Documents and versions.
- Imaging studies, series, instances and derivatives.
- EHR connections and synchronization jobs.
- AI requests, outputs and model versions.
- Central knowledge sources.
- Tenant-private knowledge sources.
- Evidence and citations.
- Specialty templates and configurations.
- Audit events and clinical decisions.

Prefer reusable clinical entities with controlled specialty extensions. Preserve original source data and provenance. Do not overwrite validated clinical records without versioning.

## 15. Technology baseline

| Component | Proposed technology |
|---|---|
| MVP API | Python 3.12+ / FastAPI (decisión vigente para el prototipo) |
| Future business application | Symfony/PHP, propuesta previa no implementada ni vigente para el MVP |
| AI and imaging services | Python 3.12+ |
| Database | PostgreSQL |
| Vector search | pgvector |
| Async processing | RabbitMQ or compatible queue |
| Object storage | S3-compatible storage / MinIO |
| DICOM services | DICOMweb-compatible component; evaluate Orthanc |
| Containers | Docker |
| Initial orchestration | Docker Compose |
| Frontend | Symfony UX / Twig or an ADR-approved web frontend |
| API | REST / JSON, OpenAPI |
| Clinical interoperability | HL7 FHIR; selected HL7 v2 adapters |
| Imaging interoperability | DICOM / DICOMweb |

Validate supported versions and compatibility before implementation. Record technology changes as ADRs.

## 16. Security, privacy and audit

Mandatory controls:
- TLS in transit and encryption at rest.
- Tenant and patient-level authorization.
- MFA for privileged and clinical accounts as appropriate.
- Secret management and credential rotation.
- Immutable or tamper-evident audit events.
- Least privilege for services and administrators.
- Data minimization and pseudonymization.
- Controlled external data transfer.
- Backup, restore and disaster recovery tests.
- Incident response.
- Retention and deletion policies.
- Secure development and synthetic test data.

No real patient data or secrets in Git. No general-purpose model training on clinical data by default.

## 17. Clinical safety and quality

- Human review for clinically meaningful AI outputs.
- Explicit uncertainty and abstention.
- Source and model traceability.
- Indication-specific clinical validation.
- Bias and subgroup evaluation.
- Usability and workflow assessment.
- Monitoring for performance drift.
- Incident and near-miss reporting.
- Model rollback and disablement.
- Clear intended-use statements and limitations.

Passing software tests is not equivalent to clinical validation.

## 18. Deployment models

### SaaS
- Centralized managed infrastructure.
- Strict logical tenant isolation.
- Organization-specific knowledge spaces.
- Managed updates and monitoring.
- Approved external and local model options.

### Private deployment
- Customer-controlled infrastructure and database.
- Private object storage.
- Configurable local or external models.
- Controlled update channel.
- Customer-specific backup and recovery.
- Optional disconnected or restricted-network operation, subject to feature compatibility.

Both modes must use the same application core and reproducible, versioned deployment artifacts.

## 19. Commercial model

Potential plans:
- Individual professional.
- Clinic.
- Enterprise.
- Private deployment license.

Commercial dimensions:
- Professional seats.
- Connected systems.
- Image storage and processing volume.
- AI usage.
- Enabled specialties.
- Integrations.
- Support and deployment model.

Commercial incentives must not influence clinical outputs or evidence ranking.

## 20. Regulatory strategy

Initial assessment:
- Peru: Law 29733 and DS 016-2024-JUS.
- Applicable clinical record and healthcare regulations.
- Law 29459 and applicable DIGEMID requirements.
- Medical software/device classification based on intended purpose.

Future markets:
- GDPR.
- EU MDR.
- EU AI Act.
- Applicable national medical device requirements.

Evaluate ISO 14971, IEC 62304, IEC 62366-1, ISO 13485 and ISO/IEC 27001 applicability. Obtain qualified regulatory advice before clinical commercialization.

## 21. Roadmap

- P0: Architecture, privacy, security, tenant isolation and integration framework.
- P1: EHR connectors, patient context, encounters and clinical documentation.
- P2: Medical knowledge, RAG/STAIR and AI provider gateway.
- P3: Image management and first-specialty AI image workflows.
- P4: Ophthalmology and dermatology clinical workflows and validated model activation.
- P5: Advanced interoperability, commercial operations and international expansion.

Image management and the AI image-analysis technical workflow are first-release scope. Clinical activation of each model is separately gated by validation and regulatory review.

## 22. Out of scope for initial release

- Autonomous diagnosis or treatment.
- Autonomous prescribing.
- Unreviewed write-back to an external EHR.
- Replacement of a hospital information system.
- Universal integration with every device/vendor.
- Training a foundation model from scratch.
- Patient-facing autonomous medical advice.

## 23. Definition of initial pilot readiness

A pilot requires:
- Secure identity and tenant isolation.
- At least one tested EHR integration path or a documented sandbox connector.
- Patient matching and provenance controls.
- Clinical encounter and documentation workflow.
- Secure image ingestion and review.
- AI image-analysis workflow with model registry and disabled-by-default clinical activation until approved.
- Medical knowledge retrieval with verifiable sources.
- Clinician review and approval.
- Audit trail.
- Backup/restore tests.
- Security assessment.
- Specialty-specific clinical validation for every enabled clinical AI indication.
- Regulatory and privacy approval for the intended deployment.

## 24. Governance

The PRD, architecture, backlog, ADRs and acceptance tests are the source of truth. Every change must be traceable. OpenCode must not silently change approved product decisions or enable unvalidated clinical functionality.
