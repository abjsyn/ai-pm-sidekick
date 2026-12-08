# 📋 Product Knowledge Core — Conventions & Standards (`conventions.md`)

This document defines the quality standards, Definition of Ready (DoR), Gherkin Acceptance Criteria rules, and artifact tier selection guidelines that govern all deliverables produced in this workspace.

---

## 🎯 1. Definition of Ready (DoR)

Before any user story can be accepted into a sprint planning session or tagged as `Ready` for engineering, it must satisfy the following checklist:

- [ ] **INVEST Criteria Adherence**:
  - **Independent**: Can be built, tested, and released without hard sequential dependencies on in-progress sprint tickets.
  - **Negotiable**: Details and implementation approaches can be refined during engineering collaboration.
  - **Valuable**: Clear value proposition stated in Concur format (*As a [persona], I want [capability], So that [business benefit]*).
  - **Estimable**: Technical scope is sufficiently bounded so engineering can assign story points ($\le 5$ points).
  - **Small**: Sized to complete within a single sprint iteration (larger stories split via SPIDR).
  - **Testable**: Contains unambiguous, verifiable acceptance criteria.
- [ ] **Gherkin BDD Acceptance Criteria**: Complete `Given/When/Then` scenarios covering happy path, negative path, and boundary conditions.
- [ ] **UI/UX Prototype Linked**: If the feature modifies the user interface, an interactive mockup from `mockups/` or Figma link is attached.
- [ ] **Non-Functional Requirements (NFRs)**: Explicit latency targets, error recovery expectations, and WCAG 2.1 AA accessibility guidelines specified.
- [ ] **Telemetry & Tracking Specified**: Key events, user analytics properties, and outcome metrics defined.
- [ ] **Grooming Readiness Score**: Achieved $\ge 85\%$ when evaluated by `/refine-user-stories`.

---

## 🧪 2. Acceptance Criteria (AC) Rules: Gherkin BDD Standard

All acceptance criteria in `standard` and `enterprise` tiers must be formatted using Gherkin `Given / When / Then` syntax:

```gherkin
Scenario: [Descriptive Title of the Flow]
  Given [initial context, user authentication state, or system precondition]
  When [the specific user or system action occurs]
  Then [the expected verifiable outcome or state change]
```

### Mandatory Scenario Coverage for Every Story:
1. **Happy Path (Primary Success Flow)**: Valid inputs, nominal system conditions, clear confirmation feedback.
2. **Boundary & Edge Conditions**: Zero/empty states, maximum input/file/rate limits.
3. **Negative & Error Handling**: Validation failures, HTTP 4xx/5xx timeouts, unauthorized access attempts.
4. **Asynchronous & Loading States**: Disabled submit controls during in-flight requests and loading indicators for actions $> 300\text{ms}$.

---

## 📐 3. Template Tier Selection Guidelines

Select the appropriate tier in `.context/harness-config.yaml` (`default_tier`):

| Dimension | ⚡ Lean Mode | 🎯 Standard Agile Mode *(Default)* | 🏢 Enterprise Mode |
| :--- | :--- | :--- | :--- |
| **Target Stage** | Seed startups, MVPs, Hackathons, Rapid spikes | Growth scaleups, Series A–C, Core product sprints | Scale enterprises, Regulated (Fintech, Health), Public cos |
| **PRD Length** | 1 Page (~400–800 words) | 3–5 Pages (~1,500–2,500 words) | 8–15 Pages (~3,500+ words) |
| **User Story Format** | Bulleted functional ACs | Full INVEST format + Gherkin scenarios | INVEST + Gherkin + Traceability Matrix ID |
| **Estimation** | T-Shirt Sizing (S, M, L) | Fibonacci Scale (1, 2, 3, 5, 8) | Story Points + WSJF Cost of Delay |
| **Compliance & Audit** | Basic sanity checks | Standard security best practices | SOC2 Type II, GDPR, Audit logging, SLA/SLO |

---

## ✅ 4. Definition of Done (DoD)

A story is marked as `Done` when:
- [ ] Code is merged via approved Pull Request with automated unit/integration tests passing.
- [ ] All Gherkin scenarios verified in staging / preview environment.
- [ ] Accessibility (WCAG 2.1 AA) and responsive layouts validated.
- [ ] Associated PRD and technical docs in `docs/` updated to reflect actual release implementation.

---

## 🔄 5. Operating Model Conventions (`operating_model`)

AI PM Sidekick supports 4 delivery operating models configured via `operating_model` in `.context/harness-config.yaml`:

| Operating Model | Core Cadence | Unit of Work | Estimation & Sizing | Primary Delivery Gate |
| :--- | :--- | :--- | :--- | :--- |
| **`scrum`** *(Default)* | 1–2 week sprints | INVEST User Stories + Gherkin ACs | Fibonacci story points ($\le 5$ pts) | Definition of Ready ($\ge 85\%$) & Sprint Goal |
| **`shape-up`** | 6-week cycles + 2-week cooldown | Shaped Pitches & Scopes | Fixed Appetite (Small = 1–2 wks, Big = 6 wks) | Betting Table approval & Circuit Breaker |
| **`kanban`** | Continuous pull flow | Backlog items with WIP limits | Cycle time & throughput metrics | WIP column limits & SLA throughput |
| **`gist`** | Iterative experiment loops | Step-projects ($\le 2$ weeks) & Tasks | ICE scoring (Impact, Confidence, Ease) | Metric validation gate to unlock next step |
