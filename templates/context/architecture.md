<!-- CONTEXT_STATUS: UNINITIALIZED -->
# 🏛️ Product Knowledge Core — Architecture & Technical Context (`architecture.md`)

> **Workspace Starter Template:** Run `python3 scripts/init-workspace.py --mode embedded --force` inside a code repository to auto-populate this file from project manifests, or run `/ingest-context` with your system architecture docs. Remove `<!-- CONTEXT_STATUS: UNINITIALIZED -->` once populated.

---

## ⚙️ 1. System Overview & Operating Mode

- **Project / System Name**: [INSERT system name]
- **Primary Runtimes & Frameworks**: [INSERT languages, frontend/backend frameworks]
- **Data Persistence & Caching**: [INSERT primary databases, ORMs, queues]

---

## 📂 2. Repository / Service Boundaries

- [INSERT key services, packages, or module directories and their responsibilities]

---

## 📊 3. Core Data Models & Entities

- [INSERT canonical domain entities, key identifiers, and ownership boundaries]

---

## 🌐 4. API Boundaries & External Integrations

- **API Protocols & Auth**: [INSERT REST / GraphQL / gRPC conventions and authentication model]
- **Third-Party Dependencies**: [INSERT payment, messaging, analytics, or external APIs and rate/SLA limits]

---

## 🛡️ 5. Non-Functional & Security Guardrails

- **Performance / Latency**: [INSERT p95/p99 targets]
- **Security & Secrets**: [INSERT authz, encryption, and secret-management rules]
