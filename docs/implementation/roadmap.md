# Implementation Roadmap

## Current repository status (2026-12-28)

The repository is at the local ingestion foundation, not at a clinical platform release. Implemented code includes a FastAPI health API, Docker Compose with PostgreSQL/pgvector and MinIO, PDF inventory, SHA-256-based original registration, and local OCR to MinIO. The working tree may contain uncommitted changes; consult Git status before treating those changes as released. No patient workflow, identity, authorization, EHR connector, RAG indexing, AI gateway, or image-analysis workflow is implemented.

The stages below remain product direction and exit criteria. Their presence does not mean they have been delivered. Stage 1's Symfony wording is superseded for the MVP by ADR `docs/adr/0001-mvp-python-fastapi.md`; any future Symfony adoption needs a new ADR.

## Stage 0 — Discovery and architecture
- Status: product and architecture documents exist; discovery and clinical/regulatory confirmation remain open.
- Confirm target EHR partners and integration standards.
- Confirm initial clinical workflows with ophthalmologists and dermatologists.
- Define intended use for each image-analysis indication.
- Threat model SaaS, private and hybrid deployment.
- Confirm regulatory classification strategy.
- Record technology ADRs.

Exit: architecture and safety assumptions reviewed.

## Stage 1 — Platform and integration foundation
- Repository and Docker environment. (Partial: local FastAPI, PostgreSQL/pgvector and MinIO foundation.)
- Application services under the currently approved MVP stack; future Symfony adoption requires an ADR.
- PostgreSQL, queue and object storage.
- Identity, organization, tenant isolation and audit.
- Connector framework and FHIR sandbox.
- Patient identity mapping.

Exit: secure tenant-aware platform with tested read-only integration path.

Current gap: the existing local database/storage/API foundation is not tenant-aware and has no EHR connector or authorization layer.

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

Current gap: only PDF inventory, original registration and local OCR exist; there is no extraction/indexing, embedding, retrieval or model gateway.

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
