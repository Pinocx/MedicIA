# Specialty Specification: Ophthalmology

> **Especificación futura.** El repositorio todavía no contiene flujos de consulta, imágenes oftalmológicas ni análisis de IA. Los criterios de abajo son metas sujetas a implementación y validación clínica/regulatoria.

## Scope

Ophthalmology is a target first-release specialty. The shared patient, encounter, clinical observation, imaging and AI infrastructure described here is not implemented yet.

## Clinical workflow
- Capture or import ophthalmology history.
- Record visual acuity per eye and measurement method.
- Record intraocular pressure, device and time.
- Record anterior segment and fundus findings.
- Attach fundus photographs, OCT studies and visual field results.
- Compare studies longitudinally.
- Generate structured encounter documentation.
- Request supported AI analysis and review results.

## Imaging
- Fundus photography.
- OCT images and reports.
- Visual field outputs.
- DICOM or vendor-specific formats where supported.

Preserve original images and device metadata. Any conversion or derivative must be traceable to the original.

## AI evaluation areas
Potential indications for separately governed evaluation:
- Diabetic retinopathy.
- Glaucoma-related structural/functional support.
- Age-related macular degeneration.
- Other conditions only after defined intended-use and validation work.

## Safety
- No model output may independently establish or exclude disease.
- Poor-quality or unsupported images must trigger abstention.
- Device, acquisition protocol and population differences must be evaluated.
- Urgent findings require specialist-approved escalation workflow.
- Clinical activation requires model-specific validation and regulatory review.

## Acceptance examples
- User can attach a fundus image to the correct patient and encounter.
- System preserves original file and metadata.
- User can compare two studies with dates and laterality.
- AI result records model/version, input reference, limitations and review status.
- Unvalidated model cannot be enabled for clinical use.
