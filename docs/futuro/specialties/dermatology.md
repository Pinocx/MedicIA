# Specialty Specification: Dermatology

> **Especificación futura.** El repositorio todavía no contiene flujos de dermatología, registro de lesiones ni análisis de imágenes. Los criterios de abajo son metas sujetas a implementación y validación clínica/regulatoria.

## Scope

Dermatology is a target first-release specialty using shared patient, encounter, image and AI infrastructure. That infrastructure is not implemented yet.

## Clinical workflow
- Capture dermatological history.
- Register a lesion with anatomical location and structured description.
- Record dimensions, evolution and relevant symptoms.
- Attach standardized clinical photographs and dermoscopy images.
- Compare images over time.
- Record clinician assessment and follow-up plan.
- Request supported AI analysis and review results.

## Image capture and metadata
Where available, record:
- Body site and laterality.
- Clinical photograph versus dermoscopy.
- Device and magnification.
- Scale/reference marker.
- Capture date.
- Image quality.
- Lesion identifier and encounter.

Do not infer missing metadata.

## AI evaluation areas
Potential indications for separately governed evaluation:
- Lesion characterization.
- Melanoma risk-support workflow.
- Basal and squamous cell carcinoma support.
- Other inflammatory or infectious conditions only with separate validation.

## Safety
- An AI low-risk output must never be represented as proof of benignity.
- The platform must not recommend delaying professional review solely based on AI.
- Poor-quality, atypical or out-of-distribution images must trigger abstention.
- Specialist review and regulatory assessment are required before clinical activation.

## Acceptance examples
- User can register multiple lesions for one patient.
- Each image is linked to the correct lesion and encounter.
- User can compare lesion images by date.
- AI result records model/version, image reference, limitations and review status.
- Unvalidated model cannot be enabled for clinical use.
