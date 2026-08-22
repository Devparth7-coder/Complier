# AURA Security Model

## Trust assumptions

The customer controls the host, network, administrators, model weights and encryption keys. AURA does not treat application counters alone as proof of isolation; acceptance combines physical/network controls, packet capture, configuration evidence and the application audit chain.

## Implemented prototype controls

- JWT authentication with Argon2 password hashing
- Role checks for build, run, approve, model and audit operations
- Deny-by-allowlist local model gateway
- HTTP clients ignore environment proxy configuration
- Models unavailable until endpoint discovery succeeds
- Upload limits, extension allowlist and SHA-256 hashing
- Human approval state for consequential graph transitions
- SHA-256-linked PostgreSQL audit events
- Request IDs and Prometheus-compatible metrics
- CSP-adjacent security headers and restricted CORS
- Internal-only Docker service network and dropped capabilities

## Production controls required

Enterprise OIDC/MFA, KMS-backed encryption, mTLS between services, WORM audit replication, SIEM integration, hardened tool workers, malware/CDR scanning, secrets manager, rate limiting at gateway, image/model signing, vulnerability management, backup/restore and HA.

## Threats

| Threat | Primary controls |
|---|---|
| Prompt injection in retrieved files | instruction/data separation, tool policy, source trust labels, adversarial evals |
| Data exfiltration through model/tool | network denial, local gateway allowlist, tool schemas, DLP policies |
| Excessive agency | least-privilege tools, approval nodes, budgets, termination conditions |
| Poisoned model or dependency | approved registry, hashes, offline SBOM, signatures and reproducible promotion |
| Cross-user retrieval | ACL payload filters and identity claims on every vector query |
| Audit tampering | hash chain, append-only DB role, WORM replication, external sealing |
| Unsafe code | disposable microVM/container, no network, seccomp, resource and filesystem limits |

## Incident response hooks

Disable endpoint, pause route, revoke user/token, quarantine source, cancel queued runs, preserve graph state and traces, export chain evidence, rotate secrets, and restore approved versions.