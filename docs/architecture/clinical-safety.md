# Clinical Safety and Model Governance

> **Gobernanza objetivo.** No existe funcionalidad clínica ni modelo de IA activado en el código actual. Este documento define las barreras que deben completarse antes de habilitar usos clínicos; no constituye validación clínica o regulatoria del MVP.

## 1. Safety principles

- Clinicians retain responsibility for clinical decisions.
- AI outputs are advisory and visibly identified.
- No autonomous diagnosis, prescribing or treatment in initial scope.
- Every enabled clinical AI function has a defined intended purpose.
- Software verification is separate from clinical validation.
- Uncertainty, limitations and abstention are first-class behaviors.

## 2. Intended-use specification

Before enabling a clinical feature, document:
- Intended user.
- Intended patient population.
- Clinical setting.
- Medical purpose.
- Input modality and required quality.
- Output and clinical role.
- Exclusions and contraindications.
- Foreseeable misuse.
- Human oversight.
- Required follow-up or escalation.
- Jurisdiction and regulatory classification.

## 3. Image-model release gates

For every model/indication:
1. Confirm rights to training/validation/test data.
2. Define representative target population and devices.
3. Separate training, tuning and independent test datasets.
4. Evaluate subgroup performance and bias.
5. Evaluate image quality and out-of-distribution inputs.
6. Define operating threshold and uncertainty behavior.
7. Conduct specialist review.
8. Conduct usability and workflow evaluation.
9. Complete regulatory assessment.
10. Approve deployment, monitoring and rollback plan.

Unvalidated models may be used only in controlled research/sandbox workflows with clear labeling and no clinical reliance.

## 4. Human review

Clinicians must be able to inspect source images and source records, see AI limitations, accept/edit/reject results, and document their decision. AI output must not be automatically inserted as a confirmed diagnosis.

## 5. Safety monitoring

Track:
- Model and version.
- Indication and input type.
- Input quality failures.
- Abstentions.
- Clinician overrides and disagreement.
- Incidents and near misses.
- Performance drift.
- Device/site/population variation.
- Latency and service failures.

Provide immediate model disablement and rollback.

## 6. Clinical red flags

Urgent escalation logic must be indication-specific, reviewed by specialists and validated. Generic LLM-generated emergency advice is not a substitute for approved triage protocols.

## 7. Governance roles

Define a Clinical Safety Officer or equivalent, specialty clinical owners, privacy/security owner, model owner and release approver. Clinical functionality cannot be released solely by a software engineer or product administrator.
