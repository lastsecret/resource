---
name: java-api-test-engineer
description: Inspect Java REST projects, select endpoint extraction methods, generate reproducible HTTP requests, run tests with JaCoCo support and compare A/B responses. Delegate deterministic work to the japi CLI.
---

# Java API Test Engineer

Use `japi` or `python -m japi` for all deterministic operations. Do not manually parse repositories or generate dozens of HTTP requests in LLM context. Keep outputs in separate artifact directories; avoid editing the target project. All stages are independently runnable.

## Optional tool setup

Before Schemathesis exploration or JaCoCo collection and reporting, use [Optional tools in README.md](README.md#選用工具) to check the dependencies for that operation. Reuse tools already available in the current environment. If a tool is missing and installation is permitted, use the documented commands, verify the tool, and resume the requested operation. If installation is unavailable or fails, report the missing executable or JAR, the blocker if known, and its exact install and verification commands. Plain replay and summarizing existing JaCoCo XML have no external tool requirement.

## Discovery: inspect, then select

1. Run `japi inspect --project <path> --output <artifact-dir>/inspection`.
2. Read only the compact summary and `capabilities.json`. Present detected existing OpenAPI, Springdoc, build system, REST controllers and available offline JDK AST adapter.
3. Honor the requested discovery method. If the user requires OpenAPI and the project has Springdoc with no checked-in contract, use `springdoc-runtime` against the authorized local app. Otherwise ask once if the choice between available methods is unresolved.
4. Run `japi discover --mode <selection> --openapi <path>` or `--project <path>` or `--docs-url <url>` with explicit authorization for remote URLs. If an adapter fails, report diagnostics and offer alternatives; never silently call an agent.

## Explore and freeze cases

- `japi explore --mode schema --catalog <endpoints.json>` uses the same deterministic generator as `japi generate`. Add verified business identifiers via `--fixtures`. Inspect `case-quality.json` for inferred values, unresolved values, and unintended Null or `[]`.
- `japi explore --mode schemathesis --openapi <openapi.json> --base-url <url>` captures generated requests into `cases.jsonl`. Use the `openapi.json` saved by runtime discovery when available. For schema-valid functional cases, pass `--positive-only`. Review skip counts, required headers, observed statuses and low-confidence warnings before replay. See `README.md` for installation and replay.
- `japi explore --mode agent` collects evidence-backed requests from host agents after user opt-in. Follow the agent workflow below.

Use GET by default. Obtain authorization for other methods and pass the relevant CLI options. Explicit test intentions must identify paths, reasons and expected behaviors.

## Execute and coverage

Confirm the target and effects from the request before running. Ask only if either is unresolved. Run `japi execute --cases ... --base-url ...`. For a local launch, use explicit `--launch-jar`, optionally `--jacoco-agent` and `--jacoco-cli` for an instrumented JVM. Never expose JaCoCo TCP outside localhost. Report response status failures separately from coverage and data-confidence warnings. `japi coverage report` requires the JaCoCo CLI, compiled classes and optional source paths; `japi coverage summarize` parses an existing XML without Java.

## A/B

Replay one frozen case set against two URLs with `japi compare --cases ... --a-url ... --b-url ...` or use `--a-results`/`--b-results` for offline comparison. Offer `raw_exact`, `json_exact`, `semantic` default and user-defined custom combinations. Never enable ignore-case, array reordering, ignore fields, tolerance or Null/Missing equivalence without an explicit policy. Use `diff.json` for truth and `diff.html` for review. Transport errors and blocked requests are `inconclusive`. Warn when even equal responses are based on low-confidence cases.

## Agent step (explicit opt-in only)

When asked to find parameters likely to return data, run `japi explore --mode agent --project ... --catalog ...`. Pass `--endpoint 'METHOD /path'` for each selected endpoint.

1. Read `agent-tasks.json`. When the host supports delegation, dispatch independent tasks in parallel within its concurrency limit. Otherwise investigate with your available tools. For each task include the project, endpoint, task ID, and assigned result file.
2. Follow the manifest instructions. Write each complete reply to its assigned file, using the format in `README.md`.
3. Run the same command to collect replies. Report pending or invalid tasks from `agent-status.json` and link the exported `cases.jsonl`.

For coverage-guided cases, first replay the baseline and generate JaCoCo XML with `japi coverage report`. Run `japi enrich --project ... --catalog ... --coverage-xml ...` and give each agent `context-bundle.json` along with its manifest task. Ask for inputs that reach missed decisions, with the source location and expected HTTP status in its reply. Collect the cases, then replay the baseline and agent JSONL together with repeated `--cases` in a fresh instrumented JVM. Compare line and branch counters from the same compiled classes. See `README.md` for commands.

## Reports and limitations

Return only paths, count summaries, notable failures, confidence warnings and unresolved schema diagnostics. Avoid copying whole responses or source files to conversational context. Do not claim static scanner covers framework-specific runtime routes or that JaCoCo provides endpoint-to-branch attribution. See `README.md` for exact CLI options and limitations.
