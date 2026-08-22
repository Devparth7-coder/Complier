# AURA — Sovereign Agentic AI Workbench

> **Private AI. Autonomous Agents. Complete Control.**

AURA is an on-premise engineering and operations control plane for enterprise AI agents. It is organized around one lifecycle:

**BUILD → RUN → OBSERVE → EVALUATE → GOVERN**

This repository is a production-quality prototype: its UI, API contracts, RBAC, graph runtime, model discovery, document parsers, audit chain, health/metrics endpoints and deployment topology are implemented. Production accreditation integrations are explicitly labelled rather than simulated.

## Product surfaces

- **Command Center:** operations, health, throughput, policy coverage and approvals
- **Agent Builder:** prompts, capability routes, tools, memory and guardrails
- **Workflow Studio:** graph nodes, conditional routing, retries, timeouts and approval gates
- **Model Gateway:** allowlisted Ollama/vLLM discovery; models are unavailable until verified
- **Data & Memory:** PDF, DOCX, CSV, text and image intake with hashes and ACL metadata
- **Live Runs:** resumable graph state and execution traces
- **Evaluation Lab:** datasets and reliability/safety/regression metrics
- **Governance Center:** RBAC, policy gates and SHA-256-linked audit evidence

## Architecture

```text
Next.js control plane
        │
FastAPI + JWT/RBAC ───── OpenTelemetry/Prometheus
        │
Custom graph runtime ─── Redis jobs/checkpoints
        ├── Model gateway ─── Ollama / vLLM (allowlisted local hosts)
        ├── Tool runtime ─── Python / SQL / document search
        ├── Memory ─── Qdrant + ACL filters
        └── Audit ─── PostgreSQL hash-linked event chain
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/SECURITY.md](docs/SECURITY.md).

## Quick start — containers

```bash
cp .env.example .env
# Change AURA_SECRET_KEY, POSTGRES_PASSWORD and bootstrap password.
docker compose up -d --build
# UI: http://localhost:3000
# API docs: http://localhost:8000/api/docs (expose API port only for development)
```

The default network is internal. The Ollama service uses an optional profile and **does not download any model automatically**:

```bash
docker compose --profile models up -d
# Stage approved model blobs offline, then use Model Gateway → Discover.
```

A model is only labelled `available` after the API successfully verifies the endpoint and reads its inventory.

## Developer setup

### Web

```bash
cd apps/web
npm install
npm run dev
```

### API

```bash
cd apps/api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=postgresql+asyncpg://aura:aura@localhost:5432/aura
uvicorn app.main:app --reload
```

## API highlights

| Route | Purpose | Required role |
|---|---|---|
| `POST /api/v1/auth/token` | JWT login | public |
| `GET/POST /api/v1/agents` | agent registry | viewer / engineer |
| `GET/POST /api/v1/workflows` | graph registry | viewer / engineer |
| `POST /api/v1/runs` | governed execution | operator |
| `POST /api/v1/runs/:id/approval` | human decision | approver |
| `POST /api/v1/models/endpoints/:id/discover` | verify runtime inventory | engineer |
| `POST /api/v1/data/upload` | parse and hash private data | operator |
| `GET /api/v1/audit/verify` | verify audit chain links | auditor |
| `GET /health/ready` | dependency readiness | platform |
| `GET /metrics` | Prometheus exposition | platform |

## RBAC roles

- `viewer`: read approved resources
- `operator`: start runs and upload inputs
- `engineer`: build agents/workflows and discover models
- `approver`: authorize gated workflow transitions
- `auditor`: inspect and verify evidence
- `admin`: platform administration

Production deployments should source roles and group claims from enterprise OIDC/LDAP. The included JWT/password flow is the requested initial implementation.

## Honest prototype boundaries

The following are implemented as interfaces/topology but require deployment-specific integration before authorization for sensitive production data:

- enterprise OIDC/MFA and collection-level directory groups;
- distributed Redis workers and durable graph checkpoint consumers;
- Qdrant embedding ingestion with organization-approved embedding weights;
- hardened code isolation using gVisor/Kata/Firecracker;
- object storage KMS/HSM integration and WORM audit replication;
- SIEM, alerting, backup/restore, HA and disaster-recovery procedures;
- certified OCR, engineering validation rules and accreditation testing.

AURA deliberately refuses to start a run when no verified local model endpoint exists. Demo metrics in the frontend are labelled as seeded operational scenarios, not live infrastructure claims.

## Security acceptance gates

Before production authorization:

1. Replace every default secret and disable bootstrap credentials.
2. Enforce host/VLAN egress denial and external-DNS denial.
3. Terminate TLS using organization-issued certificates.
4. Integrate enterprise identity, MFA and separation of duties.
5. Move tool execution to hardened, disposable workers.
6. Configure encrypted storage, backup, restore and retention.
7. Pin image digests and model hashes; produce an offline SBOM.
8. Run prompt-injection, data leakage, load, failover and penetration tests.
9. Capture PCAP plus exported audit-chain evidence during acceptance.
10. Obtain the security/accreditation approval required by the customer.

## License

Apache-2.0. Open-weight model licenses remain separate and must be reviewed per model.
