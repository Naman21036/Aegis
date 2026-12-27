# ADR 0002: Self-Hosted Docker Compose Deployment

- **Status:** Accepted (Phase 0)

## Context
DPDP Shield is privacy infrastructure designed to inspect and minimize sensitive personal data before it leaves an organisation's boundary. Introducing mandatory cloud dependencies (AWS, RDS, KMS, S3, ElastiCache, ECS) would add cost, lock-in, and external control-plane exposure.

## Decision
Deploy DPDP Shield as a **self-hosted stack using Docker Compose** on a local machine or self-hosted server. No AWS or managed cloud service dependencies are included in the planned architecture.

## Rationale
- Aligns with developer-first, reproducible local onboarding and privacy-sensitive self-hosted deployments.
- Eliminates cloud account friction, recurring infrastructure costs, and unnecessary third-party storage/KMS dependencies.
- Keeps persistent data, encrypted token vaults, and audit metadata inside the operator's controlled environment (only sanitized prompts leave to Mistral).

## Alternatives Considered
- **AWS-managed stack (ECS/RDS/KMS/S3/ElastiCache):** Rejected because `plan (3).md` explicitly excludes AWS dependencies and targets self-hosted operation.
- **Kubernetes from day one:** Rejected as premature operational complexity for the initial release.

## Consequences
- **Positive:** Reproducible local and server deployments, zero cloud lock-in, full operator control over databases and volumes.
- **Negative:** The operator is responsible for host hardening, TLS termination, key file permissions, backups, and restore testing.
