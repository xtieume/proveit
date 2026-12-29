---
name: goalrun-harness
description: Use when asked to set up development rules and lifecycle skills, bootstrap or refresh a project's test harness, connect existing runners across languages, or scaffold a feature folder with a versioned spec. Handles empty projects, mixed-language repositories, and existing verification profiles.
---

# Goalrun Harness

**Discovery records candidates. Require evidence from the configured verifier.** Keep the
project's commands, test names and review rules authoritative.

## Default request: /goalrun-harness setup harness cho dự án này đi

Own the entire setup. A single request authorizes local setup and checks.
Do not ask the user to prepare a profile, bindings, commands or templates.
Resolve the installed skill directory from this SKILL.md. Work in the
requested project and never install from the target project's own scripts.

Check for a native `.harness/profile.json` before preparing bindings. If it
belongs to another harness, follow
[A project that already has its own harness](#a-project-that-already-has-its-own-harness)
instead of the default setup below. If `scripts/harness` is a directory in
a regular Proveit project, use the printed `./.harness/harness` launcher
where these instructions say `./scripts/harness`.

1. Inspect existing instructions, task scripts, manifests, remotes, CI,
   tests and hooks. Read instruction bodies and infer equivalent roles.
   BEFORE invoking setup, init, feature or sync, enumerate all existing rule
   and skill sources (including hidden .agents and .claude directories).
   Compare each body with assets/skills/ and assets/rules/. For every role choose reuse
   by name, bind an equivalent source, or generate a missing role. Write all
   mappings to .harness/bindings.json now. Running setup first can leave
   redundant default skills even after correcting the mapping.
2. Run `python3 -I "<skill-directory>/scripts/harness.py" setup --root .`.
   This creates or upgrades the project and rechecks convergence. It enables
   the generated pre-push hook in a free default Git hook location.
3. Handle every agent follow-up yourself. Integrate existing launchers,
   mirror commands, custom checks and hooks without dropping prior behavior.
   Use assets/skills/implement-feature/SKILL.md as the shared procedure.
   Write project-specific additions in .harness/implementation.md: entry points,
   commands by module, applicable design or migration rules, approval and rollback.
   Use facts from this checkout. Preserve existing notes. Keep the common procedure
   and project-owned skills intact. Sync and read the rendered implementation skill.
   Link the workflow from the project's entry point. Route ordinary feature
   requests there to the bound implement-feature skill. Keep local procedures
   and fill gaps using the stage contracts through review and authorized PR/MR.
   Compare final sources to the initial inventory. For each mapped role ensure
   no redundant default was created. If setup preceded binding, repeat on a
   clean copy with bindings first. Preserve user-authored files. Connect approved test
   commands to profile gates and CI. If only drift checks exist, create
   a project test job for the detected provider with the required runtime,
   locked dependencies and `python3 -I .harness/tools/gates.py test`.
   Inspect the actual framework. For a standard-library Python suite use
   `python3 -m unittest discover -s tests` when appropriate. Verify nonzero
   discovered tests and a deliberate failure before trusting the command.
   Inspect exclusions for local evidence.
   Do not invent product features, test results or remote permissions.
4. Run the installed setup again after integration. Run offline lint,
   validate all instruction links and exercise a disposable feature in an
   isolated copy. Run applicable local checks. Verify push rejection and
   provider description checks without publishing. Report actual paths,
   coverage, untested requirements and any unresolved integration.
   A clean generator exit alone does not complete setup.

### Setup is complete only when

A clean generator exit is not a finished harness. `setup` prints `agent
follow-up:` lines and ends by saying setup is not complete. Run
`python3 "$HARNESS" status --root .` and resolve or waive every item it reports
(see "Confirm setup is actually complete" below) before claiming completion:
real test/build/lint commands traced to files and run once, a CI job that runs
`python3 -I .harness/tools/gates.py test`, and `00-project-overview` plus
`project.name` rewritten for this project.

A minimal CI test job is one workflow under `.github/workflows/` (or a job in
`.gitlab-ci.yml`) that installs the toolchain and runs
`python3 -I .harness/tools/gates.py test`. Use the setup action matching the
stack: `actions/setup-java` (plus `android-actions/setup-android` for Android),
`actions/setup-go`, `actions/setup-python`, `actions/setup-node`, and so on; on
GitLab use an image that already has the toolchain. Keep on-target and device
tests in a separate manual or hardware job.

## Prepare the project

Set `HARNESS` to this skill's `scripts/harness.py`. Work from the project root
on POSIX with Python 3.9+. Use the project's actual checkout, not a parent
directory containing multiple unrelated repositories.

- [ ] Read repository instructions, build files and CI. Check whether an
  existing `.harness/profile.json`, launcher or spec already covers the request.
- [ ] Run `python3 "$HARNESS" init --root .` once. `$HARNESS` is this skill's
  `scripts/harness.py`; after `init` it is mirrored into the project at
  `.harness/tools/harness.py`, so `python3 -I .harness/tools/harness.py <cmd>`
  is an equivalent way to run the same command (likewise `gates.py`). On
  subsequent tasks, run
  `python3 "$HARNESS" sync --root . --check` before edits and before delivery.
  Exit 0 means current, 1 means pending writes, 2 means conflict or input error.
  For 1, run `sync` without `--check` in the authorized workspace and inspect
  the diff. Repeat the check. For 2, preserve edits and reconcile against the
  project profile. Never reset the generated checksum to hide a conflict.
- [ ] Wire this check into the project's existing agent instructions or
  verification entrypoint when setting up automation. Use a portable path
  resolved at runtime, never a developer's home directory. CI should check
  drift without writing. No background service is required.

### Provider setup

Initialization copies the packaged Proveit issue and review templates, lint job,
offline helpers and optional pre-push hook. Detect the provider from Git remotes
or project files. Default to GitHub for an empty directory. Set
`--platform gitlab` for private domains, `--platform both` for mirrors, or
`--platform local` for local-only repositories that use the `pre-push` hook
without GitHub/GitLab CI workflows (a local-only repo can opt into CI later with
`--platform github`, `--platform gitlab`, or `--platform both`). Switching an
existing `github`, `gitlab`, or `both` repo in-place with `--platform local`
detaches managed CI/template files while keeping them on disk; pass `--prune-ci`
with `--platform local` to remove unmodified managed CI/template files instead
(manually edited files are preserved and reported as conflicts).
Preserve existing commands and policies. A simple GitLab include list is extended automatically. Otherwise merge
`- local: "/.gitlab/proveit.yml"` into its top-level include list. Check stage
compatibility and the merged pipeline before delivery. The local check only
checks the include spelling. Review existing hooks before enabling the local
hook (see [starter](assets/proveit/README.md)). For a second provider, use `--platform both`. Do not remove existing automation automatically. Commit generated files including
dotfiles. Both provider jobs check drift on pushes and proposed changes.

Run `python3 -I .harness/tools/harness.py sync --check` for offline lint.
Use the installed skill for upgrades. Scripts and managed templates with
manual changes are conflicts. Preserve and reconcile before proceeding.
Check the real case from its module, for example:

```sh
python3 .harness/tools/check.py --case test_hold -- python3 -m pytest -k test_hold --junitxml={report}
python3 .harness/tools/check.py --format go --case TestHold -- go test -json -count=1 ./...
```

Choose a unique case name. A skipped, missing or ambiguous result blocks proof.
For other formats use native project runners with equivalent count checks.

Read `.harness/index.json` as a generated index. Its `inputs` track manifests,
lockfiles and the original profile. Resolve `runners[].ref` from that profile's
`checks` or `verification.runners`. Prefer the existing project launcher to
preserve its filtering and result handling. Inspect each candidate before
execution. Keep manual commands in the project profile. A directory may have
only lint or build commands, so verify each runner's purpose.

For an empty project, leave the feature list empty until a real requirement
exists. For mixed projects, match each affected module to its profile or
`fallback_argv` in its `cwd`. Built-in discovery only seeds a first guess for a
few common manifests (Go, Python, Dart/Flutter, JavaScript/TypeScript, .NET).
It is a hint, not the authority, and it is deliberately not a long per-stack
list. A stack it does not name (Gradle/Android, Kotlin/JVM, C/C++ firmware via
PlatformIO, ESP-IDF or CMake, Rust, Swift, or anything else) is **not**
unsupported: you read the project yourself (next section) and write the real
commands into the profile. Never guess a command you have not traced to a file.
Treat missing sources, conflicting package managers, missing tools or services
as preparation gaps. Do not substitute a passing example for missing product
tests. Bind service tests to isolated resources within the granted scope.

While `profile.discovery` is `"auto"` (the default), every `sync` re-seeds a
guessed check and `test` gate from any recognized manifest, so a check you
delete comes back. Once you have taken over the wiring by hand — especially for
a stack discovery guessed wrong, or a project that honestly has no tests — set
`"discovery": "manual"` (any non-`"auto"` value) so `sync` freezes `checks` and
`gates` to exactly what you wrote and discovery stays a read-only hint. To leave
the `test` gate unused, **remove** the `"test"` key from `gates` entirely; an
empty list (`"test": []`) is rejected (`test: empty or unknown checks`) and
aborts the sync.

## Read the project and write its commands

You are the one who understands the project; the scripts only scaffold and
check. Whatever the stack, read the real evidence and derive the configuration
from it, citing a file for every conclusion:

- [ ] **Modules and commands.** Read the manifests, build scripts, task files,
  CI jobs, README and directory layout. For each module determine its real test,
  build and lint commands and the directory they run in. Use the project's own
  wrapper or task runner (for example `./gradlew`, `make`, `pio`, `cargo`,
  `npm run`) exactly as its docs do. Add each as a named check in
  `.harness/profile.json` with `cwd`, `argv` and `timeout`, and put the unit
  test check in the `test` gate. Record the source file for each in
  `.harness/implementation.md`. If a task name is uncertain (product flavors,
  custom conventions, a generated task graph), write what you found and that it
  needs manual confirmation rather than inventing one.
- [ ] **Device, secret and service needs.** Mark commands that need a device,
  emulator, credential, database or network as such in `implementation.md` and
  keep them out of the default blocking gate. A gate must be runnable in CI
  without hardware or secrets.
- [ ] **Project rules and skills.** The shipped rules and the lifecycle skills
  are a small neutral frame. Keep what applies, drop what does not, and add the
  project's own rules and skills (for example Android permissions and lifecycle,
  firmware GPIO and flash safety, a data migration rule). Write them as
  project-owned sources under `.agents/rules/` and `.agents/skills/`, or as a
  bound equivalent in `.harness/bindings.json`, so they survive `sync` and the
  next skill upgrade. Fill `project.name` and `project.components` and rewrite
  `00-project-overview` with this project's real entry points and modules.
  Do not create rules or skills just to reach a count.
- [ ] **Confirm it is real.** Run the test, build and lint commands you wrote.
  You cannot self-attest this: run the `test` gate through `gates.py` itself,
  which records each real outcome to the gitignored `.harness/gate-runs.json`
  ledger. The gate counts as proven only once the ledger holds **both** a real
  pass **and** a deliberate failure of the *same* command (break the code or a
  fixture, run the gate red, then restore it and run it green). The deliberate
  failure must be a **test catching wrong behavior** — change a value in the
  product code (preferred) or an expected value so a real test case fails. A
  compile error, a missing tool, or a wrong command does not count: it proves
  nothing about what the test detects. A command that
  only ever exits zero cannot fail on purpose, so it can never be proven — which
  is the point: it was never a real test. Changing the command or its directory
  invalidates the record. Where a toolchain, device, database or secret is
  missing, say so with the reason instead of claiming a result.

The profile keys you edit here are plain JSON: each check is
`"<name>": {"cwd": ".", "argv": ["./gradlew", ":app:testDebugUnitTest"], "timeout": 600}`
under `checks`, and each gate is a gate name mapped to a list of check names,
`"gates": {"test": ["<name>"]}`. Build and lint are ordinary named checks; gate
them under their own gate name only if you want them enforced, and keep ones
that need a device, secret or service out of every blocking gate. Every check
you declare must then land in some gate or be excused: `status` lists each
`checks` entry that is in no gate at all (`ungated_check`). Put each in the
`test`, `build` or `lint` gate it belongs to — a project with twenty real host
tests must gate those twenty, not leave them loose while only a harness
self-test is gated (**a test of the harness itself is never the project's test
gate**) — or, for one you deliberately keep out of every gate (a device test, a
slow nightly suite), give it a reason in `profile.ungated`, a map of check name
to reason: `"ungated": {"host-device": "needs a connected board; runs in the hardware job"}`. To reuse a
project's own rule or skill instead of a generated default, map its role in
`.harness/bindings.json`, keyed by the numbered rule role or the skill role,
for example `{"rules": {"03-testing": "03-project-testing"}, "skills": {"review-code": "review-change"}}`.

### A project that already has its own harness

Coexistence activates when `.harness/profile.json` exists and has none of
Proveit's marks: `discovery`, `packages`, a `checks` object that is empty or has
`argv` entries, `gates` that list check names, `verification`, or an earlier
Proveit index. `verification` does not count next to a `gates` or `checks` shape
that Proveit cannot read. A marked profile with a mistake still raises an error.

It also activates on a first setup when the project has no `.harness/profile.json`
and already keeps 20 or more rules and skills of its own under `.claude` and `.agents`, so
setup does not edit each of them. To integrate with those files instead, create
`.harness/profile.json` with `{"schema": 1, "discovery": "auto", "checks": {}}`
before setup.

1. Run the trusted installed command
   `python3 -I "$HARNESS" setup --root .`. Proveit creates its profile,
   tools, launcher and workflow guide under `.harness/proveit/`.
   The guide links to project instruction sources and lists roles to map.
   Keep the native profile, specs, rules, skills, CI, hooks, and issue and
   PR templates as the project owns them. Use its feature-authoring
   procedure because Proveit's `feature` command is disabled here.
2. In `.harness/proveit/profile.json` add named `checks` with `cwd`,
   `argv` and `timeout`, and list the real test checks under `gates.test`.
   Use `./.harness/proveit/harness sync` to refresh the guide and index.
   Run `./.harness/proveit/harness gate test --plan`, then
   `./.harness/proveit/harness gate test` for a pass, a deliberate
   assertion failure in a disposable copy, and a pass after restoring.
3. Run `./.harness/proveit/harness status` and
   `./.harness/proveit/harness sync --check`. The same readiness checks
   apply, including real pass/fail evidence and CI test coverage. The
   profile and local run ledger live inside the Proveit directory.
   Report the printed agent follow-ups for the user to decide. CI,
   pre-push, and change description integration are opt-in and use
   the project's own conventions.

## Confirm setup is actually complete

`setup` only scaffolds; a clean generator exit is **not** a finished harness.
Run `python3 "$HARNESS" status --root .` (also `python3 -I .harness/tools/harness.py status`)
to list everything still missing at once. `status` reads the generated
`.harness/index.json`, so after editing a rule, the overview or the profile run
`sync` first — an edit to `00-project-overview` only clears `generic_overview`
once `sync` has refreshed the index. It exits non-zero while any hold:

- `no_tests`: no check is in the `test` gate and no reason is recorded.
- `untested`: a declared gated check cannot run (missing directory, or `argv[0]`
  resolves to neither a file in its `cwd` nor a program on `PATH`). Relative
  `PATH` entries are evaluated from the check's `cwd`.
- `no_test_run`: the `test` gate is runnable but the ledger
  (`.harness/gate-runs.json`) does not yet hold both a real pass and a deliberate
  failure of its current command. `status` only reads that ledger; it cannot see
  whether a command exercises anything, so run the gate both red and green
  through `gates.py`, or state why not. If the sandbox cannot run the real gate
  at all (a pinned dependency it may not fetch, a device it does not have), keep
  the gate as the genuine command that CI runs and waive `no_test_run` with that
  reason — do not weaken the gate (for example baking in `--offline`) just to
  make it exit here. Limits worth knowing: the ledger proves a
  command *ran and could both pass and fail*, not that its assertions are
  meaningful; it is local and gitignored, so a fresh checkout starts unproven;
  and it keeps only the latest pass and fail per check.
- `failed_gate`: the latest recorded run of a current gated check failed.
  The report names the stage and check. Rerun the gate after restoring the
  deliberate test fault or fixing the failure. Rerun if an older ledger
  recorded a pass and failure in the same second and their order is unknown.
- `generic_overview`: `00-project-overview` is still the shipped frame rather
  than this project.
- `no_ci_test` (when `platform` is `github`, `gitlab`, or `both`, and the `test` gate has a check): no CI file under `.github/workflows/` (or `.gitlab-ci.yml` /
  `.gitlab/proveit.yml`) runs the `test` gate or the project's own test command,
  and no reason is recorded. Either `gates.py test` or the raw command (for
  example `go test ./...`) counts. Comments and gate previews with `--plan`
  do not count.
- `no_hook_test` (when `platform` is `local` and the `test` gate has a check):
  no active, executable `pre-push` hook runs the `test` gate, the project's own
  test command, or `.harness/tools/push.py` with every `test` check wired into
  `gates.pre-push`, and no reason is recorded. Comments and gate previews with
  `--plan` do not count.
- `ungated_check: <name>`: a check declared in `checks` sits in no gate. Gate it
  (test/build/lint) or give it a reason in `profile.ungated`. This is what stops
  a project with an existing harness from looking complete while most of its real
  checks run in no gate.

For a genuine exception (an empty project, a project that has product code but
no tests yet, or a toolchain you cannot install here), record the reason under
`completion` in the profile, for example
`"completion": {"no_test_run": "product code only; no test files yet, so the gate cannot be driven red"}` with keys
`no_tests`, `untested`, `no_test_run`, `generic_overview`, `no_ci_test` or `no_hook_test`. A
waived item is reported as waived, not silently passed. Resolve or waive every
item before you report setup complete.

## One feature per folder

- [ ] Search current specs by behavior first. Reuse a matching ID. For a new
  feature run `python3 "$HARNESS" feature --root . --title "Hold a room"`.
  Give `--id F-0042` only for a reserved ID. The script honors existing flat
  IDs and creates `docs/specs/F-NNNN/spec.md` from `docs/specs/_template.md`.
  Preserve legacy flat files. Keep optional diagrams and rules in the folder.
- [ ] Fill the draft from the source. Replace blank rows with stable
  `REQ-NNNN-NN` IDs, source quotes and distinguishable cases. Record exclusions,
  dependencies and affected code paths. On edits bump the revision for a
  substantive change, preserve surviving IDs and recheck dependent features.
  Example: a shorter hold changes both room expiry and late refund behavior.
  Keep executable assertions in the native test tree and evidence in the run.

## Verify the wiring and hand off

- [ ] Check one known case with the intended filter, then a nonexistent ID.
  Require positive execution counts and the exact intended ID in fresh native
  results. A zero exit with no matches, only skips or another case must fail.
  Separate preparation errors, timeouts and assertion failures. If starting
  from scratch, use a disposable example, break it, confirm that same case
  fails, restore, rerun and clean up. Report only harness readiness for this.
- [ ] Inspect the project-owned `.harness/verify.sh`. Use the selected verifier's
  preparation steps and run `./scripts/harness verify` for final evidence.
  Existing custom launchers need an equivalent entrypoint. Preserve the adapter
  during upgrades. Changing it invalidates prior results. Run ./scripts/harness sync to refresh the implementation skill and index. Repeat affected checks
  and require fresh evidence for the entire scope before declaring completion.
- [ ] The default [Goalrun adapter](assets/adapters/goalrun.sh) requires a prepared
  run. Follow the installed Goalrun instructions for spec, ledger and mutations.
  Export GOALRUN (engine path), GOALRUN_RUN and GOALRUN_TOKEN privately.
  Verify that the proof covers the whole ledger and is current. Other adapters
  can use different commands and evidence formats without changing project templates.

## Change descriptions

Always include all 15 template sections in order, including drafts and updates.
Fill each with actual results or N/A and a concrete reason. State pending work
explicitly. Never check an unverified item. Validate the body file before submission
with `python3 .harness/tools/description.py BODY.md`. After GitLab description edits,
start a new merge request pipeline. Require the description job in merge settings.

## Project-owned profile

Keep tool sources in packages.goalrun and packages.code_review_expert.
Migrate matching legacy top-level pins once. Stop on conflicting pins.
Preserve additional packages and local notes. For an intentional upgrade,
check the repository, version, commit and path together. Recompute the
Goalrun scripts_sha256 from the verified checkout using the canonical
script ordering and line endings in policy.py. Repeat full verification.

Initialize .harness/profile.json even in an empty project. With discovery set
to auto, sync refreshes generated checks and keeps edited commands. Profiles
without this opt-in stay untouched. Add project-specific commands as named
checks with cwd, argv and timeout. Review candidate commands before execution.
For custom launchers, connect lint and verification without replacing existing
gates. Reconcile existing provider templates with the 15 required headings.

Discovery skips hidden directories and directories named node_modules, dist,
build, vendor, venv, bin, obj, __pycache__, target, cache or coverage. Add
project-relative file or folder globs with `"discovery_ignore": ["demo/",
"**/generated/**", "apps/*/package.json"]`. Use slash separators. Matching
is case-sensitive. A single star stays within one segment and a double-star
segment matches zero or more levels. Matching folders are pruned before
descent. These exclusions only affect discovery. Explicit checks, files read
by test commands and changed-file coverage still follow project policy.

## Apply the project policy

Read the actual rule and skill bodies, hooks, CI and release jobs first.
Populate the profile with approved project commands and scope, including
ci_areas, dependencies (changed area to affected areas), gates, release stages,
branch policy and protected files. Use the same named gates locally and in CI
via python3 -I .harness/tools/gates.py STAGE. Keep privileged publication in
the trusted provider job. Preview commands with --plan. Test drift and failures.
The generated index inventories rules and skills. Reuse the project's source
and check mirrors. Feature records in .harness/features/F-NNNN/feature.json
link specs to allowed paths, dependencies and required checks. Review each link.
For every push include Feature: F-0001 r3 (actual ID and revision) as a commit
trailer and F-0001 r3 under Feature and revision in the change description.
Preserve existing approval hooks and integrate .harness/tools/push.py with
Git's pre-push stdin and remote name. Check full history for scope comparisons.

## Feature folder maintenance

Run sync to upgrade existing folder features. Each .harness/features/F-NNNN/
contains feature.json and generated requirements.md, testcases.md and
dependencies.json. Edit requirements and cases in the linked source spec.
Edit dependency and check mappings in feature.json. Review history.md after
each revision. Record implementation steps and rollback in plan.md. Add decisions and rationale to decisions.md, and store only
sanitized evidence under evidence/ by revision and tested commit. Never
treat a generated folder or historical result as current proof.

### Evidence filenames

Use `python3 .harness/tools/evidence.py .harness/features/F-0001/evidence/r3 2026-12-27 925050b`
with the actual revision, recorded local test date and unique Git short ID.
Fill the returned file with observations. The helper allocates the next number
within the revision, starting at 01. Use only digits, underscores, hyphens
and lowercase hexadecimal in the stem for Windows compatibility.
Append `--rename` to move an existing SHA.md unchanged. Check references
and verify the content after migration. Never infer the test date from the
commit date or a fresh checkout. Keep undated legacy notes until confirmed.

Run sync after adding evidence. Indexed paths are retained across revisions.
Restore missing files before syncing. Only rename legacy notes before their
first sync. Keep indexed originals when adding new notes.

## Install the development lifecycle

Use lower-case kebab-case action names for skills and numbered topic names
for rules. Route requests to add, modify or extend behavior to implement-feature.
Use define-feature for the specification step only. Reuse the feature ID on
changes. Older project-owned names can be bound to these roles. Keep handwritten
procedures, approval rules and history intact.

Read each source rule and skill body, including its trigger, commands, output
and recovery actions. Compare project hooks and provider checks with the roles
in assets/skills/ and assets/rules/. Exact role names are reused automatically. For a
different name that covers the same work, write project-owned
`.harness/bindings.json` before the first sync, for example
`{"skills":{"implement-feature":"implement-extension-change","verify-feature":"verify-worktrans"}}`.
Use the same role-to-source mapping under `rules` for equivalent rules.
Do not map by a keyword alone. Preserve specialist skills and source mirrors.

Run sync and inspect `.harness/workflow.md`. Confirm the module checks,
nine rule roles and eleven stage links, including `open-pr`. Link the guide
from existing agent instructions when the project owns its entry point.
Run the project's mirror generator if applicable. Update feature scope and
revision for changed requirements. Run lint twice around a no-op sync.
Check that deleting a bound skill fails in an isolated copy. Use the guide
to hand off between stages. Only run authorized external operations.
Refresh after a change to the stack, review policy, checks or provider.
Generated defaults update while unchanged. Edits transfer ownership to the
project. Edit bindings and sources rather than the derived guide or index.

Use `code-review-expert` at the review stage when installed. Keep any project
reviewer and approval hook. For offline projects the generated review-code
skill and workflow guide include a self-contained review procedure. Record
the actual method used and never impersonate an unavailable reviewer.

## Synchronize rules and skills

`init`, `sync` and `sync-agents` share the reconciliation pass in
[sync_agents.py](scripts/sync_agents.py). Run `scripts/harness sync-agents --check`
for a read-only preview and `scripts/harness sync-agents` to apply. This also
refreshes profile, feature links and the index. For a project-owned launcher
wire this command to `python3 -I .harness/tools/harness.py sync-agents`
before running the existing mirror generator. Forward --check to both.
Never run arbitrary project scripts as part of discovery.

Create missing roles on setup. For authored instructions keep the original text
outside the harness markers. Edit local guidance outside those markers. Change
bindings, languages or gates at their source, then sync. Conflicting edits inside
a managed block require reconciliation. Restore deleted bound sources from Git.

In a Git checkout discovery also respects Git exclusions for untracked inputs. discovery_ignore controls discovery only. Never use it to drop changed paths, skip explicit checks or narrow the verifier's fingerprint.

For a UI project configure evidence.ui.argv and screens from the real project. Reuse an existing browser runner or write a small headless producer that takes the output directory as its final argument. Exercise a complete interaction and assert visible results. Bind test or release-check in hosted CI. Verify with the test gate on clean HEAD, inspect actual PNGs, then prove --check fails after tampering in a disposable copy. For reproducible environments set baseline_dir to approved PNGs. Keep it empty when no approved reference exists and disclose that limitation.
