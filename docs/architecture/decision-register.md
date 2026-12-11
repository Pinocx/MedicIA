# Open Architecture Decisions

These decisions require confirmation during discovery and must be recorded as ADRs before implementation depends on them.

| ID | Decision | Initial direction | Required evidence |
|---|---|---|---|
| DEC-001 | First Peruvian EHR integration partner | Select one pilot connector | Vendor APIs, sandbox, customer demand |
| DEC-002 | FHIR version/profile | Per connector | Partner capability statement |
| DEC-003 | Legacy HL7 v2 support | Adapter if required | Pilot integration requirements |
| DEC-004 | DICOM server | Evaluate Orthanc and alternatives | DICOMweb, security, operations, licensing |
| DEC-005 | SaaS tenancy strategy | Shared DB with strong tenant scope; assess schema/RLS | Threat model and operational assessment |
| DEC-006 | Clinical terminology | Evaluate SNOMED CT, ICD and local requirements | Licensing and Peru clinical workflow |
| DEC-007 | Image AI models | No default model selected | Intended use, rights, validation and regulatory status |
| DEC-008 | External AI providers | Approved provider allowlist | DPA, region, retention, training policy |
| DEC-009 | Local model runtime | Select per private deployment needs | Hardware, performance, privacy and validation |
| DEC-010 | Private deployment topology | Docker baseline; production sizing per customer | Customer infrastructure and SLA |
| DEC-011 | Clinical record ownership/write-back | Read-only EHR integration first | Customer workflow and legal review |
| DEC-012 | Data retention and deletion | Jurisdiction/customer-specific policy | Legal and clinical record requirements |
