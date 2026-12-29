# AI Architecture

> **Diseño objetivo.** El código actual aún no implementa gateway de modelos, RAG/STAIR, embeddings ni análisis de imágenes. El pipeline existente se limita a inventario PDF, registro del original y OCR local. Las secciones siguientes son requisitos futuros y no describen capacidades activas.

## 1. Responsibilities

The AI platform consists of distinct capabilities:
- AI gateway and provider abstraction.
- Clinical context assembly.
- Medical knowledge retrieval (RAG/STAIR).
- Clinical language tasks.
- Image-analysis orchestration.
- Safety and policy checks.
- Evaluation, monitoring and model governance.

Do not conflate general LLM reasoning, evidence retrieval and image inference. They have different validation requirements.

## 2. AI gateway

All model calls must pass through a server-side gateway.

Responsibilities:
- Provider adapters and normalized request/response contracts.
- Tenant BYOK and Medicia-managed credentials.
- Model capability registry.
- Data classification and provider policy enforcement.
- Approved region and retention checks.
- Cost/usage tracking.
- Timeouts, retries and rate limits.
- Request correlation and audit metadata.
- Model/version pinning and rollback.

The gateway must never expose provider secrets to the browser.

## 3. Provider routing

Routing must consider:
- Task type.
- Modality.
- Clinical risk class.
- Data sensitivity.
- Tenant configuration.
- Provider contract and processing location.
- Model validation status.
- Latency, availability and cost.

If no approved provider satisfies policy, abstain or route to an approved local model. Do not silently downgrade privacy controls.

## 4. Clinical context assembly

Build a minimum-necessary context package from authorized sources:
- Patient facts.
- Encounter facts.
- Imported EHR facts.
- Clinician-entered facts.
- Image-analysis outputs.
- Knowledge evidence.

Each item must include provenance and status. Context assembly must apply patient and tenant permissions before any model call.

## 5. RAG and STAIR

Pipeline:
1. Query classification.
2. Specialty and clinical-question extraction.
3. Authorization and collection filtering.
4. Hybrid retrieval (lexical + vector).
5. Hierarchical STAIR expansion.
6. Evidence quality/applicability assessment.
7. Deduplication and contradiction identification.
8. Context assembly with citations.
9. Answer generation.
10. Citation verification and response validation.

Central and organization-private sources must be visibly distinguished. Private-source retrieval must enforce organization permissions before content enters model context.

Evidence ranking should consider evidence type, study design, population, risk of bias where available, publication/update date, guideline status, geography and applicability. Similarity score must not be described as clinical certainty.

## 6. Image AI

Image AI is a first-release architectural goal. No image-AI workflow is implemented in the current repository.

Required components:
- Modality and file validation.
- Image quality assessment.
- Preprocessing/derivative pipeline with reproducible versions.
- Model registry.
- Intended-use and exclusion criteria.
- Validation profile and dataset provenance.
- Inference service.
- Output schema and uncertainty representation.
- Human review.
- Monitoring and rollback.

Separate model families and validation for:
- Dermatology clinical photographs.
- Dermoscopy.
- Ophthalmology fundus photography.
- OCT.

Do not assume a model trained on one modality, device, population or image protocol generalizes to another. No clinical activation until indication-specific validation and regulatory review are complete.

## 7. Output contract

Every clinically relevant output should carry:
- Task and intended use.
- Patient/encounter reference (internal identifiers only).
- Model/provider/version.
- Prompt/workflow version where relevant.
- Input references and provenance.
- Knowledge citations.
- Output timestamp.
- Limitations and uncertainty.
- Safety-check status.
- Human-review status.
- Whether output is draft, reviewed, accepted or rejected.

## 8. Safety behavior

- Abstain on unsupported tasks or poor-quality images.
- Surface missing or contradictory inputs.
- Do not invent citations.
- Do not present generated text as source-record fact.
- Do not make unsupported numerical disease probabilities.
- Provide escalation messaging for validated red-flag workflows.
- Do not autonomously prescribe or write to an EHR.
- Keep unvalidated models in sandbox/research mode.

## 9. Evaluation

Maintain versioned evaluation sets with lawful provenance and appropriate de-identification. Evaluate per intended use and subgroup, including sensitivity, specificity, calibration where applicable, failure modes, image quality robustness, device variation and workflow impact. Clinical acceptance thresholds must be approved by qualified specialists and documented before release.
