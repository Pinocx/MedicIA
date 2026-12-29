# ADR-0001: Product and Architecture Baseline

**Status:** Historical product baseline; technical stack decision superseded for MVP by `docs/adr/0001-mvp-python-fastapi.md`
**Date:** 2026-11-04

## Context
Medicia IA starts in Peru with ophthalmology and dermatology, supports physicians, integrates with existing EHRs, manages and analyzes medical images from the first release, and supports central plus tenant-private knowledge and external/local AI models.

## Decisions
- Symfony/PHP is the primary business application.
- Python is the AI and image-processing service layer.
- PostgreSQL and pgvector are the initial relational/vector data platform.
- S3-compatible private storage is used for documents and images.
- HL7 FHIR is the primary interoperability target; selected HL7 v2/vendor adapters may be added.
- DICOM/DICOMweb is the imaging interoperability target.
- The application supports SaaS and private deployment.
- EHR integration is prioritized over EHR replacement.
- Image management and image-analysis workflow are first-release scope.
- Clinical activation is gated per model and intended use.
- Central knowledge and organization-private knowledge remain logically separated.
- Both external and local models are supported through a policy-enforcing gateway.

## Consequences
The first release has more integration and governance complexity than a standalone clinical application. The architecture must include connector lifecycle, provenance, patient matching, imaging metadata, model governance and tenant-aware retrieval from the beginning.

This document records the initial product/architecture proposal, not the current implementation. The MVP decision made on 2026-12-11 selects Python/FastAPI; Symfony is not the active backend baseline. PostgreSQL/pgvector and MinIO are present in the local development foundation, while the other capabilities above remain future requirements.

## Revisit when
A target EHR partner, imaging infrastructure, regulatory assessment or deployment customer requires a materially different technical choice.
