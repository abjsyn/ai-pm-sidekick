# AI PM Sidekick — Self-Dogfood Product Context (`examples/dogfood-context/`)

This directory contains **AI PM Sidekick's own product context** (personas Paula/Eric/Gina, TVRS North Star Metric, OST opportunities, Wardley Map, and PDRs), preserved as a complete reference example and dogfooding fixture.

## Usage

- **Seed into `.context/` for demoing or developing AI PM Sidekick itself:**
  ```bash
  python3 scripts/init-workspace.py --seed-dogfood --force --no-gui
  ```
- **Run mechanical gate verification against this populated fixture:**
  ```bash
  python3 scripts/verify-context-gate.py --mode pre-skill --skill create-prd --context-dir examples/dogfood-context
  ```
