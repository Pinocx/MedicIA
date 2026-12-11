# Implementation Roadmap

## Stage 0 — Discovery and architecture
- Confirm target EHR partners and integration standards.
- Confirm initial clinical workflows with ophthalmologists and dermatologists.
- Define intended use for each image-analysis indication.
- Threat model SaaS, private and hybrid deployment.
- Confirm regulatory classification strategy.
- Record technology ADRs.

Exit: architecture and safety assumptions reviewed.

## Stage 1 — Platform and integration foundation
- Repository and Docker environment.
- Symfony and Python services.
- PostgreSQL, queue and object storage.
- Identity, organization, tenant isolation and audit.
- Connector framework and FHIR sandbox.
- Patient identity mapping.

Exit: secure tenant-aware platform with tested read-only integration path.

## Stage 2 — Clinical workflow
- Patient context.
- Encounter and notes.
- Imported EHR data with provenance.
- Consent and access-purpose controls.
- Document management.
- Clinical review workflow.

Exit: clinician can work with authorized patient context without replacing the source EHR.

## Stage 3 — Knowledge and AI foundation
- Provider gateway.
- BYOK and local model adapter.
- Medical source catalog.
- Ingestion pipeline.
- Hybrid RAG and STAIR.
- Citation verification.
- Clinical assistant draft workflow.

Exit: traceable evidence retrieval and controlled AI requests.

## Stage 4 — Imaging foundation and specialty workflows
- Image ingestion and private storage.
- DICOM evaluation/integration.
- Dermatology lesion and dermoscopy workflow.
- Ophthalmology fundus/OCT workflow.
- Image-analysis orchestration and model registry.
- Evaluation datasets and specialist review.

Exit: complete image workflow; clinical model activation remains gated.

## Stage 5 — Indication-specific clinical validation
- Validate each image model and intended use.
- Evaluate target population and device variation.
- Complete usability and clinical workflow studies.
- Complete regulatory assessment.
- Approve or reject clinical activation per model.

Exit: only approved indications are enabled for clinical use.

## Stage 6 — Pilot and commercial readiness
- Private deployment packaging.
- SaaS operations.
- Monitoring, support and incident response.
- Backup/restore.
- Subscription and usage metering.
- Pilot review and controlled rollout.

Exit: release approval by product, security, privacy, clinical and regulatory owners.
