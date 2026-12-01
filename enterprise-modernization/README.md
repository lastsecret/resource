# Enterprise Modernization v0.15.2

OpenRewrite First · Knowledge-driven · Behavior Assurance

Spring Boot 3.5.x → 4.0.x → 4.1.x staged Maven migration with Java 17/21 policy, scoped dependency analysis, knowledge-driven Agent tasks, protected baseline tests, and a reviewed Quality Gate. Start with **[MANAGED-WORKFLOW.md](MANAGED-WORKFLOW.md)**. New migrations default to a fresh timestamped `<project>/.modernization/sessions/` directory. Explicit external sessions remain supported; old location-based task sessions are explicitly rejected. Internal rule IDs, scanner/report schemas, workflow module and internal module names remain unchanged; sessions predating acceptance integration must not be reused.

## Current capabilities

- Hybrid Recipe execution: successful discovery with a missing trailing Boot 4.1 composite preserves the available 4.0 Rewrite stage and assigns 4.1 to Knowledge Pack + Agent. The exact final target and all existing verification requirements remain mandatory.

- v0.15 managed workflow: `start`, `next`, `status`, `submit`, `approve`, `resume`, `report`. Engine-driven transitions, readiness policy, early Recipe discovery, bounded operator-driven repair, and approved working-tree snapshot. See [MANAGED-WORKFLOW.md](MANAGED-WORKFLOW.md).

- Managed project-local sessions: `init` without `--session` creates a timestamped session, returns its path, preserves historical sessions and excludes the reserved directory from Git and analysis. See [Session location and isolation](V014-WORKFLOW.md#session-location-and-isolation).

- [Task aggregation](TASK-AGGREGATION.md): group candidates by rule/module, preserve all observed locations, require explicit semantic finding groups, and report task and finding counts separately.

- [Acceptance integration](ACCEPTANCE-INTEGRATION.md): attach the 135 existing acceptance specifications to rule tasks and global policies; require per-case applicability, test mapping, evidence and closure.
- `modernize acceptance-template` command, acceptance preflight before Rewrite preview/application, case-aware response/approval checks, and acceptance metrics in the final report.
- Preserves all 100 rules, original 135 specifications, original scanner and candidate Recipe catalog and Jackson feature-specific guard. Does not claim that the knowledge cases have been globally executed.
- v0.14.4 centralizes Maven launch policy: native Windows batch launcher support, online artifact resolution by default, explicit offline mode, and local capture logs. All knowledge rules, acceptance specs and migration safeguards are unchanged. See [Maven execution policy](V014-WORKFLOW.md#maven-execution-modes-and-windows).

## Install as an Agent Skill

Copy or extract the entire `enterprise-modernization/` directory into the agent's skills directory (for Claude Code, `~/.claude/skills/enterprise-modernization/`). The root [SKILL.md](SKILL.md) is the sole discoverable skill entry; invoke `/enterprise-modernization` where the agent supports slash invocation, or ask the agent to use the enterprise-modernization skill. Do not install a separate adapter or copy only the Markdown file. Keep the included directories intact. The archive name contains the engine version; the installed directory and skill name do not. For a new installation replace the old standalone `modernization-v014` skill to avoid ambiguous selection. The main CLI remains usable directly. Installation does not automatically execute Maven or install dependencies.

## Start

```sh
python3 -m pip install -r requirements.txt
python3 tools/modernize.py start --help
python3 tools/verify_policy.py
# New managed migration (use your own config; see managed guide for approved recipe/JDK options):
python3 tools/modernize.py start --project /absolute/path/to/project --config /absolute/path/to/config.json
# Retain the returned session path for every subsequent CLI command.
python3 -m unittest discover -s tests -v
# Optional self-contained synthetic CLI smoke (NOT real Maven/Java/Recipe execution)
python3 tests/fixtures/smoke_cli.py --output /absolute/path/to/new-smoke-output
```

## Package map

| Location | Purpose |
|---|---|
| `tools/modernize.py` | Managed and legacy migration entry point |
| `tools/maven_exec.py`, `tools/maven_inventory.py` | Shared cross-platform Maven launcher, execution mode and dependency capture |
| `tools/workflow15.py` | State machine, policy, Agent handoffs and checkpoints |
| `tools/workflow14.py`, `tools/acceptance_gate.py`, `tools/task_scope.py` | Orchestration, test contracts, rule/case mapping, verification and final gate |
| `rules/`, `deltas/`, `catalog.json`, `sources*`, `compatibility/`, `constraints/` | Knowledge, provenance and version policy |
| `acceptance-cases.yaml`, `detectors/`, `recipes/`, `schemas/` | Acceptance specifications, scanner strategies, recipe reference and configuration contract |
| `SKILL.md`, `agent-adapter/migration-analysis/ANALYSIS.md` | Root Agent Skill and optional read-only analysis procedure |
| `tests/`, `verification-fixtures/`, `examples/`, `benchmarks/` | Engineering tests, reproducible verification fixtures, config examples and optional benchmark templates |
| `EVIDENCE-POLICY.md`, `JACKSON-EFFECTIVE-CONFIG.md`, `UNDERTOW-TOMCAT-CONVERSION.md`, `VERSION-ROUTING.md` | Normative evidence and specialized migration guidance |
| `MIGRATION-CONFIG-GUIDE.md`, `HYBRID-WORKFLOW.md` | Configuration and analysis integration guidance |

## Optional scanner-only workflow

For read-only analysis use `tools/resolve_evidence.py` and `tools/summary_report.py` with their existing v0.13 report formats. See [HYBRID-WORKFLOW.md](HYBRID-WORKFLOW.md). The scanner-only path never approves a migration or closes knowledge acceptance cases. Use the main workflow for all migration gates.

## Requirements and limits

Python 3.10+, Git, real JDK(s), trusted Maven project, installed Maven and approved pinned artifacts resolvable through the configured Maven repositories or local cache. Windows inventory launch is implemented; native Windows end-to-end verification is still required. Online and offline Maven can execute code; neither is a sandbox. Full Maven reactor/effective Spring profile resolution, arbitrary external runtime checks, and actual Agent lifecycle are not fully automated. No actual runtime migration or production certification is claimed by the Python tests or synthetic smoke. Read the workflow and evidence policy for the full scope. Raw local evidence can contain sensitive data.

## MariaDB JDBC security policy

Follow [MARIADB-JDBC-SECURITY.md](MARIADB-JDBC-SECURITY.md). Resolved MariaDB JDBC versions below 3.5.10 or exactly 3.5.10 (CONJ-1345) require target remediation, even when managed by the Spring Boot BOM. Recommend 3.5.11 or an approved newer compatible stable version. Do not add an unused driver. The baseline finding does not block migration start; the final gate independently checks the actual target dependency graph. Use existing Maven/Nexus resolution, not mandatory offline mode.
