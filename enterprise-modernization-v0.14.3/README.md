# Enterprise Modernization v0.14.3

OpenRewrite First · Knowledge-driven · Behavior Assurance

Spring Boot 3.5.x → 4.0.x → 4.1.x staged Maven migration with Java 17/21 policy, scoped dependency analysis, knowledge-driven Agent tasks, protected baseline tests, and a reviewed Quality Gate. Start with **[V014-WORKFLOW.md](V014-WORKFLOW.md)**. Use a fresh session for v0.14.3. Internal rule IDs, scanner/report schemas, workflow module and existing skill paths remain compatible in name; sessions predating acceptance integration must not be reused.

## Current capabilities

- [Acceptance integration](ACCEPTANCE-INTEGRATION.md): attach the 135 existing acceptance specifications to rule tasks and global policies; require per-case applicability, test mapping, evidence and closure.
- `modernize acceptance-template` command, acceptance preflight before Rewrite preview/application, case-aware response/approval checks, and acceptance metrics in the final report.
- Preserves all 100 rules, original 135 specifications, original scanner/recipe selection and Jackson feature-specific guard. Does not claim that the knowledge cases have been globally executed.
- v0.14.3 is a distribution cleanup of v0.14.2; migration logic and knowledge are unchanged. Historical requirements, GUI planning, redundant handbooks and old audit/changelog files are excluded. Release audit is distributed separately.

## Start

```sh
python3 -m pip install -r requirements.txt
python3 tools/modernize.py --help
python3 tools/verify_policy.py
python3 -m unittest discover -s tests -v
# Optional self-contained synthetic CLI smoke (NOT real Maven/Java/Recipe execution)
python3 tests/fixtures/smoke_cli.py --output /absolute/path/to/new-smoke-output
```

## Package map

| Location | Purpose |
|---|---|
| `tools/modernize.py` | Main staged migration entry point |
| `tools/workflow14.py`, `tools/acceptance_gate.py` | Orchestration, test contracts, rule/case mapping, verification and final gate |
| `rules/`, `deltas/`, `catalog.json`, `sources*`, `compatibility/`, `constraints/` | Knowledge, provenance and version policy |
| `acceptance-cases.yaml`, `detectors/`, `recipes/`, `schemas/` | Acceptance specifications, scanner strategies, recipe reference and configuration contract |
| `agent-adapter/modernization-v014/` | Main Agent Skill; `migration-analysis/` is the read-only scanner adapter |
| `tests/`, `verification-fixtures/`, `examples/`, `benchmarks/` | Engineering tests, reproducible verification fixtures, config examples and optional benchmark templates |
| `EVIDENCE-POLICY.md`, `JACKSON-EFFECTIVE-CONFIG.md`, `UNDERTOW-TOMCAT-CONVERSION.md`, `VERSION-ROUTING.md` | Normative evidence and specialized migration guidance |
| `MIGRATION-CONFIG-GUIDE.md`, `HYBRID-WORKFLOW.md` | Configuration and analysis integration guidance |

## Optional scanner-only workflow

For read-only analysis use `tools/resolve_evidence.py` and `tools/summary_report.py` with their existing v0.13 report formats. See [HYBRID-WORKFLOW.md](HYBRID-WORKFLOW.md). The scanner-only path never approves a migration or closes knowledge acceptance cases. Use the main workflow for all migration gates.

## Requirements and limits

Python 3.10+, Git, real JDK(s), trusted Maven project, installed Maven and approved pinned artifacts available via local cache/approved repository. Offline Maven can execute code; it is not a sandbox. Full Maven reactor/effective Spring profile resolution, arbitrary external runtime checks, and actual Agent lifecycle are not fully automated. No actual runtime migration or production certification is claimed by the Python tests or synthetic smoke. Read the workflow and evidence policy for the full scope. Raw local evidence can contain sensitive data.
