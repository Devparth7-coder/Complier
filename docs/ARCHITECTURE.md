# AURA Architecture

## Bounded contexts

1. **Workbench:** agents, prompts, workflows, tools, data and model routes.
2. **Runtime:** graph transitions, checkpoints, retries, approvals and artifacts.
3. **Control plane:** identity, RBAC, policies, model inventory and configuration.
4. **Assurance:** traces, metrics, evaluations, audit chain and evidence export.

## Runtime state machine

A workflow is a versioned directed graph. Nodes have a kind, handler, timeout and retry budget. Edges are selected by named outcomes (`success`, `failure`, `approval_required`, or domain routes). State includes `_next` and `_trace`, making execution checkpointable after every node. Approval nodes stop execution instead of pretending to complete; an authorized human transition resumes or rejects the run.

## Model abstraction

Agents reference a **capability route**, not a fixed model. A route resolves against verified endpoint inventories, policy constraints, modality, context requirements and health. The gateway supports Ollama and OpenAI-compatible vLLM APIs. URL host allowlisting and `trust_env=False` prevent proxy-mediated escape.

## Data plane

Upload intake validates size/type, extracts supported content, calculates SHA-256, writes immutable object references, creates chunk metadata and attaches ACL claims. A production ingestion worker embeds chunks using an approved local embedding model and upserts Qdrant points with source/ACL/version payload.

## Failure model

- Model timeout → bounded retry → alternate approved route → failed state
- Tool error → bounded retry → failure edge → human review
- Worker loss → resume from persisted `_next`
- Approval timeout → escalation policy; never implicit approval
- Dependency outage → readiness fails; queued work does not execute
- Audit failure → fail closed for consequential mutations

## Scale path

Stateless API replicas sit behind an internal load balancer. Redis Streams/Celery-compatible workers consume run nodes. PostgreSQL is the transaction system; Qdrant is rebuildable from source objects and metadata. Model runtimes scale independently by capability pool. OpenTelemetry trace IDs correlate API, graph node, model and tool spans.