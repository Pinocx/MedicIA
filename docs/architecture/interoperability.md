# Interoperability and EHR Integration

> **Diseño objetivo.** No hay conectores FHIR, HL7, DICOM ni integraciones EHR implementados en el código actual. Estos requisitos orientan el producto y requieren historias, pruebas y acuerdos de integración antes de considerarse disponibles.

## 1. Strategy

Integration with existing EHR/HIS systems is a priority. Medicia IA should complement existing systems and avoid forcing migration or replacement.

## 2. Standards and formats

Evaluate and support according to partner requirements:
- HL7 FHIR resources and profiles.
- HL7 v2 messages for legacy systems.
- DICOM and DICOMweb for imaging.
- Secure document exchange.
- Vendor-specific REST/SOAP APIs through isolated adapters.

Do not assume one FHIR version or profile fits every Peruvian provider. Record the supported version/profile for each connector.

## 3. Initial resource mappings

Map where available:
- Patient.
- Encounter.
- Practitioner.
- Organization.
- Observation.
- Condition.
- AllergyIntolerance.
- MedicationStatement / MedicationRequest as applicable.
- DiagnosticReport.
- ServiceRequest.
- Procedure.
- DocumentReference.
- ImagingStudy.
- Consent.

## 4. Connector contract

Each connector must define:
- Vendor/system and version.
- Supported resources and operations.
- Authentication and scopes.
- Data direction.
- Polling, event or batch behavior.
- Mapping rules.
- Identifier strategy.
- Error/retry behavior.
- Rate limits.
- Data provenance.
- Security assessment.
- Test fixtures and sandbox availability.

## 5. Read and write policy

Default: read-only integration.

Write-back requires:
- Explicit product and customer approval.
- User authorization and confirmation.
- Validation against target system constraints.
- Idempotency and duplicate prevention.
- Audit event.
- Reconciliation and error handling.
- Clinical governance approval.

Never write AI-generated diagnoses, prescriptions or notes into a source EHR without explicit professional approval.

## 6. Patient matching

Use source identifiers and assigning authorities first. Probabilistic matching may produce candidates but ambiguous matches require human resolution. Never merge based solely on name similarity.

## 7. Peru readiness

Create a country integration profile. Validate locally used EHR vendors, health information exchange requirements, national identifiers, terminology, coding systems and applicable interoperability guidance with Peruvian healthcare partners and regulatory experts before production.
