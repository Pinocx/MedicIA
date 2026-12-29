# Deployment Architecture

> **Estado actual:** solo existe un entorno de desarrollo local con Docker Compose (FastAPI, PostgreSQL/pgvector y MinIO). SaaS, despliegue privado de producción e híbrido son objetivos de producto; no están empaquetados ni verificados como despliegues soportados.

## 1. Supported modes

- SaaS multi-tenant.
- Private customer deployment.
- Hybrid deployment with explicitly defined data and processing boundaries.

## 2. Common components

- Symfony application/API.
- Python AI services.
- PostgreSQL and pgvector.
- Asynchronous queue.
- Private object storage.
- DICOM service where required.
- Reverse proxy/TLS.
- Monitoring and centralized logs with PHI redaction.

## 3. Private deployment

Provide versioned container images, environment templates, health checks, migration process, backup/restore instructions, upgrade/rollback procedure and offline/local model configuration where supported.

Customer owns infrastructure and access policy. Remote support access must be disabled by default and explicitly authorized and audited.

## 4. Hybrid deployment

Document each data flow:
- Data category.
- Source and destination.
- Processing purpose.
- Location/region.
- Encryption.
- Provider/processor.
- Retention.
- Access control.
- Failure behavior.

Identifiable clinical data must remain in customer-controlled infrastructure unless the customer has explicitly approved the transfer and legal/security requirements are met.

## 5. Operations

- Health/readiness endpoints.
- Resource limits.
- Queue monitoring.
- Database migrations.
- Backup and restore tests.
- Log retention.
- Vulnerability patching.
- Disaster recovery.
- Model deployment and rollback.
- Connector monitoring.

## 6. Docker Compose

Docker Compose is the initial development and small deployment baseline, not an assertion that it is sufficient for every large hospital production environment. Production topology must be sized and reviewed per customer.
