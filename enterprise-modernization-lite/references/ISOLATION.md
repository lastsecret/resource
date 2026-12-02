# Internal snapshot isolation (Lite)

Default layout, relative to the **actual Maven reactor root**:

```text
.modernization/
  lite/
    .gitignore
    YYYYMMDD-HHMMSS[-NNN]/
      baseline/
      snapshot.json
      checks.csv
      progress.md
      logs and reports
```

Keep existing Full and Lite runs. No Git dependency, clone or clean-tree requirement. Never recursively copy `.modernization`, `.modernization-lite` or `.git`, including links and nested occurrences. These exclusions cannot be removed via `--keep-dir`. The optional helper rejects redirected output paths (symlink/junction) in the reserved tree, not ordinary source symlinks. Its local ignore file covers new Lite artifacts, not previously tracked files; preserve an existing ignore file and check Git status if Git is in use. No project-root ignore change is needed. Keep snapshots and logs private.

## Live analysis and execution

- Run commands from the explicitly selected live reactor root, never a previous run. Enumerate actual Maven modules from POM/profile declarations, not a recursive list of all POMs. Ordinary Maven reactor, source and resource defaults do not include `.modernization`. Check custom broad module, source/resource, assembly, formatting, test discovery, analysis or cleanup paths (including `.` and parent paths) before executing affected goals. Exclude the reserved directories in any such configuration; make only necessary changes, preferably invocation-scoped. If exclusion cannot be made safe, don't run the conflicting goal until resolved; continue independent analysis. Do not let `clean` or a custom deletion task remove backups.
- For **every** OpenRewrite execution (`run`, `dryRun`, `runNoFork` and equivalent), merge the following argument with any existing exclusions; do not silently discard project exclusions. Patterns are repository-root-relative, with root and nested forms intentionally explicit. If POM/execution-level configuration overrides the CLI property, set the effective exclusion list in the scoped plugin configuration instead. Never run Rewrite on the baseline; verify no module or alias resolves to a migration directory. Do not use broad recursive source discovery as a substitute for Maven module discovery.

```sh
"-Drewrite.exclusions=.modernization,.modernization/**,**/.modernization,**/.modernization/**,.modernization-lite,.modernization-lite/**,**/.modernization-lite,**/.modernization-lite/**,**/target/**"
```

The same argument is available via `python <SKILL_ROOT>/scripts/lite.py rewrite-exclusions`; pass it as one argument to Maven, not as a shell command. See [Rewrite guide](REWRITE.md) and [official plugin documentation](https://docs.openrewrite.org/reference/rewrite-maven-plugin).

- Every main Agent/Subagent live file search, IDE/LSP query, directory listing, file inventory and manual diff must exclude reserved paths and generated outputs. Prefer module-specific source/config roots. Example for ripgrep (run at live root; no symlink following):

```sh
rg --hidden -g '!.modernization' -g '!.modernization/**' -g '!**/.modernization/**' -g '!.modernization-lite' -g '!.modernization-lite/**' -g '!**/.modernization-lite/**' -g '!.git/**' -g '!**/target/**' 'SEARCH_PATTERN' .
```

Other search tools must prune these directories before traversal, including nested directories; don't just filter results afterwards. Don't include paths that resolve via links into reserved directories. Preserve legitimate source packages named `target` by using explicit module source roots if needed. Never read historical snapshots as live code or dependency evidence.

## Focused baseline tests

Run Maven explicitly in the selected `baseline/` directory (or specify its POM with `-f` and the correct working directory). Add only focused test sources/fixtures, not production fixes, in the baseline. Check that relative parents/modules, custom paths, wrapper/settings and Maven/Git-dependent plugins do not resolve to the live project or another run; Git may discover the enclosing live repository because the snapshot is nested. Never use a baseline command that writes outside the baseline (except normal configured Maven cache). Record any non-isolated build as UNKNOWN rather than parity evidence; use a separately isolated temporary test copy only if needed and explicitly record it. No full baseline build by default. No mandatory extra dry-run or hash of the entire tree.
