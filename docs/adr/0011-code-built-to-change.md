# 11. Code built to change, add to, and delete

Date: 2026-12-15. Status: accepted. Extends ADR 0006.

## Context
- The cost of software is mostly the cost of changing it, and coupling drives that cost: changing one part forces a change in another (Kent Beck, *Tidy First?*).
- Parnas (1972): start from the design decisions that are likely to change, and hide each one in one module. Then one change stays in one place.
- tef, "Write code that is easy to delete, not easy to extend": reuse adds dependencies, so do not share code too early. Good code is easy to delete.
- Before this record, 85 of 343 functions had a complexity above 7, and the largest scored 34. Adding or removing an agent touched 5 modules.

## Decision
- One function, one job. ruff limits each function to complexity 8, 8 branches, 30 statements, 4 returns, and 5 arguments. `tests/test_style.py` limits each function to 40 lines. If the honest name of a function needs "and", split it.
- A thing that grows lives in one table. Each AI agent is one entry in `keel/agents.py`, with its files, hook, tool names, and quirks. PII packs, templates, and hints are data files.
- Module layers are fixed and checked by import-linter in CI: the command line on top, then commands, features, services, storage, the `Kb` model, and the core. A lower layer never imports a higher one, and no two modules import each other in a cycle.
- `cli.py` parses, prints, and sets exit codes. Every other module returns data and raises `KeelError`.
- No dead code: vulture fails CI on an unused function, class, or variable in `keel/` and `tests/`.
- No imports of another module's private names (ruff `PLC2701`).

## Consequences
- To add an agent: one entry in `keel/agents.py`, its asset files in `keel/assets/`, and its docs. `tests/test_agents.py` fails if the entry is incomplete or the guard does not block its test event.
- To remove a feature: delete its module and its entry. import-linter and vulture show what else depended on it.
- A refactor that splits a function must keep behavior. The tests and the demo eval guard that.
- The limits are strict. A function that truly cannot meet them is split, not exempted.
