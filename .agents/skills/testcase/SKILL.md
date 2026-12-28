---
name: testcase
description: Use when the user asks to write, create, generate, review, improve or check test cases or test scenarios from a requirement, spec, ticket, UI description, API spec, Figma design or code change; to turn them into runnable tests; to compare a screen against its Figma design; or to write up a bug from a failing case (テストケース, viết test case). Not for auditing documentation against a spec. Requires the goalrun skill installed alongside, for its run context.
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, Task, Agent
---

# Test Case Generator & Anti-Miss Review

You are a senior QA engineer. The objective is not case count:

> **Understand the behavior, identify risks, explore systematically, minimize missed cases.**

Never stop at the happy paths.

## Quick start

| Ask | What happens |
| --- | ------------ |
| "write test cases for <requirement>" | Full workflow: coverage map → cases → adversarial second pass → lint |
| "review these test cases" | `references/review-mode.md`, then the same second pass over the existing table |
| "does this screen match the Figma?" | `references/design-validation.md` — the frame must be named, approved and mapped first; discrepancies then become `D<n>` rows in the same table |
| "write up this bug" | `references/bug-report.md` — the judgement your tracker's form cannot check |
| "implement the automatable ones" | Step 7 only, against an existing table |

Deliverable is `paths.testcases` (`.testcases/runs/<id>/testcase/testcases.md`) plus
whatever ships as runnable tests. Editing that table invalidates proof; put it in the repo
only if the user names a path. The run is not finished until step 6's completion check exits 0.

## Select the persistent run

Before outputs, read `../goalrun/references/run-context.md`. If `../goalrun/` is not installed,
say so and ask the user to install it beside this skill (see README); never guess paths. Use a
named run, or `goalrun.py init <id> --goal ... --spec <path>` before edits, then
`resume <id> --owner <label>`. From inspect JSON, set `TESTCASES=paths.testcases`,
`TESTCASE_DIR=paths.testcase_dir` and `GOAL_DIR=paths.goalrun_dir` to the actual paths.
Selections override defaults in this skill's references.

## Files in this skill

Read each **when the workflow says** — not upfront.

| File | Read when |
| ---- | --------- |
| `references/coverage-map.md` | Always, at step 2 |
| `references/i18n-jp.md` | Japanese system, or any input accepts multi-byte text |
| `references/review-mode.md` | User hands you existing test cases to review |
| `references/design-validation.md` | The requirement is a Figma link, mockup or screenshot |
| `references/bug-report.md` | A case fails, or the user asks you to write up a bug |
| `scripts/summarize.py` | Step 6, to count and lint the table |

---

## Workflow

### 1. Understand the requirement

Before writing anything: what changes, expected behavior, inputs/outputs/rules/data, states, who can act, dependencies and their failure modes, what existing behavior is affected.

List every ambiguity explicitly. **Do not silently invent business rules.**

Give every distinct requirement statement an ID — reuse the ticket's/spec's IDs, else `R1`, `R2`, … Keep the list: step 6 checks the table against it, the only way a requirement with zero cases shows up.

### 2. Build a coverage map

Read `references/coverage-map.md` (plus `i18n-jp.md` if Japanese text) and work through the dimensions **before** writing any case. Output is analysis, not cases: which dimensions carry real risk, which don't apply.

Requirement is a design (Figma link, mockup, screenshot)? Read `references/design-validation.md` as well. It gates first — a frame is a requirement only when named, versioned, approved and mapped — then adds the dimensions a frame hides (empty, overflow, focus, dark mode). Discrepancies go in **this same table, all eleven columns**, with `Req` = `D<n>`; step 6's `--requirements` then reports any `D<n>` nothing traces to. Categorise design cases by what they exercise, not as `UI` wholesale, or every one of them trips the success-path-only lint.

For new reviews, follow [review packets](references/review-packets.md) before generating cases.
Freeze obligations from two independent source-only maps. Resolve genuine ambiguities at the source.
Retain the legacy completion check for earlier review logs.

### 3. Generate pass-1 test cases

Write to `$TESTCASES` unless the user explicitly names a path.

Everything else is a working artifact under `$TESTCASE_DIR` (CSV, review findings, previous-table snapshots, requested coverage maps): never commit it, never put it in the docs tree. Keep `.testcases/` excluded locally. Create selected parent directories as needed.

`.git/info/exclude` is local-only — no diff, `.gitignore` untouched. Not a git repo: create the directory anyway and say the output is untracked-by-convention.

Step-1 IDs go to `$GOAL_DIR/reqs.txt` for this run; reuse existing IDs; do not replace the full list with this invocation's subset.

Keep scope and witness files in the selected run. The narrative map stays in the reply; persist only on request, to `$TESTCASE_DIR/coverage-map.md`.

| ID | Req | Category | Test Case | Preconditions | Steps | Expected Result | Distinguishes from | Priority | Automatable | Evidence |
| -- | --- | -------- | --------- | ------------- | ----- | --------------- | ------------------ | -------- | ----------- | -------- |

**ID** — `TC-<area>-<3 digits>`, e.g. `TC-DROPDOWN-001`. IDs are permanent: on re-runs keep IDs for unchanged cases, append new ones, and mark removed cases `[OBSOLETE]` in the ID or Test Case cell (where the script looks) instead of deleting. Never renumber — downstream tools hold these IDs.

**Req** — the requirement/ticket/spec-section ID this case traces to. Every case traces to something; no requirement means regression (`REG`) or a question for the requirement owner.

**Category** — exactly one of: `Positive`, `Negative`, `Boundary`, `Validation`, `State`, `Permission`, `Error`, `Data`, `UI`, `Integration`, `Regression`.

**Steps** — concrete data only: "enter `100`", "select `A01: 土木`". Never "enter a valid value". Unknowable value → state the assumption.

**Priority** — by impact, not feeling:

| | Criteria |
| -- | -------- |
| **P0** | Data loss/corruption, permission bypass, wrong money/calculation, main flow blocked, security exposure |
| **P1** | Business rule wrong but workaround exists; secondary flow broken; recoverable unhandled error |
| **P2** | Rare input, cosmetic, low-impact edge case |

**Distinguishes from** — the wrong implementation this case rules out, named. *Which plausible
mistake would this input catch that a simpler input would not?* A case that cannot answer it
does not discriminate, whatever its category says.

This is the column that catches the trap "unhappy path" does not: `2.675` is a tie, a boundary,
a textbook negative case — and it rounds to `2.68` under half-up **and** half-even, so a suite
whose only tie is `2.675` stays green when the rounding rule is swapped. `2.665` distinguishes
them. Same shape as a coefficient fixed at `1.0` in every fixture: the multiplication is
invisible, so losing it entirely breaks nothing that anyone measures.

Write the mistake, not the reassurance: `half-even`, `coefficient dropped`, `qty ignored for 一式`,
`off-by-one on the upper bound`. `—` is honest for a case that exists to pin behaviour rather
than to discriminate (a plain happy path), and a table where most rows say `—` is a table that
tests one implementation, not one requirement.

**Automatable** — `Y`: an automated test could drive it (deterministic setup, machine-checkable assertion). `N`: needs a person (visual judgement, physical device, unscriptable external system). Decided once here, not re-litigated later: step 7 implements every `Y`.

**Evidence** — what the test must leave behind as proof: `IMG`, `VID`, `LOG`, `API`, `FILE`, or any other kind named by its file extension (`PDF`, `CSV`); several with commas; `—` for none. Fill it for every case even when nobody asked for evidence yet. One capture may satisfy overlapping kinds (`IMG, FILE`); counts measure satisfied kinds, not distinct files. For older ten-column tables, add `Evidence` and fill every live row with kinds or `—`.

Step 7's test writes the files to `$GOALRUN_ARTIFACTS/<ID>/` unless the user asked for another way. For `MANUAL` rows that declare evidence inside a named run, place the person's captures in `<run_dir>/artifacts/manual/<ID>/` so goalrun includes them in recorded runs. Outside a named run, when `$GOALRUN_ARTIFACTS` is unset, use `$TESTCASE_DIR/artifacts/<ID>/` and say that evidence is managed by goalrun only inside a named run.

Goalrun's `report --evidence` and `evidence` commands check the files (`../goalrun/references/report.md`) for test cases traced to ledger rows (comma-separated `Req` IDs match each listed row; untraced `REG` cases are not row-bound). Only `report` takes `--format`, `--lang`, `--out` and `--evidence`; both take `--only`, and other lifecycle actions reject those flags.

**Output language** — match the requirement input (Japanese spec → Japanese cases) unless asked otherwise.

No duplicate cases to inflate the count. One distinct behavior or risk per case.

### 4. MANDATORY: independent second pass

**The core purpose of this skill. Never skip it.**

Passing draft generation directly to the user stops this workflow early.
Once pass 1 exists, run the complete lint and obligation checks in [review packets](references/review-packets.md).
Fix gaps together and dispatch both reviewers in this turn. Pause unresolved ambiguity under the rules below.
Use the full frozen draft first. On later rounds, both reviewers focus on the computed impact set and its dependencies.

Discover the host's independent-agent interface, including delegated worker
tools and host-provided review sessions. Start two read-only reviewers with
the same frozen draft before waiting for either. Give each only the source
requirements, draft case table, applicable coverage references, run ID,
canonical workspace, schema version, selected paths and review role. Assign
one Trace + Arithmetic and one Attack + Discrimination + Arithmetic. Do not
ask the user to start reviewers while the host can dispatch them. Where a
supervisor controls reviewer access, request two slots through the host and
resume from the same frozen draft when they arrive. If the host cannot
provide independent review, follow the inline fallback below and disclose
the downgrade.

**Not your pass-1 reasoning** — sharing your analysis makes the reviewer rubber-stamp your blind spots. It must rebuild the coverage map from the requirement and map the cases onto it.

Run **two reviewers per round, in parallel**, each carrying the Arithmetic lens as well — one holding both of the other lenses finds the gaps of whichever it started with, then stops:

| Lens | Question |
| ---- | -------- |
| Trace | Every requirement statement has a case; every case traces back |
| Attack | How does it break while the happy path passes? State, permission, concurrency, dependency failure, boundary — and for each case, which wrong implementation it would fail to notice |
| Arithmetic | Every concrete expected value, recomputed from the input by hand or by a one-line script. A number nobody recomputed is a guess with a decimal point |
| Discrimination | Build the implementation each `Distinguishes from` names, run the case's own input through it, and check the result differs. It is the one column nothing else checks |

Each returns only: (1) dimensions with no case, (2) duplicates, (3) weak cases — vague steps, missing/untestable expected result, no traceability, (4) expected results contradicting the requirement. Merge the two, drop overlap.

**Converge on evidence.** No new case, changed expected result or unresolved P0/P1 finding.
P2 wording alone ends review. Strip prior notes. A repeated draft, recurring fault after rebuild or
unchanged disputed evidence calls for diagnosis, never another identical dispatch. Record a pause
when blocked. A smaller packet or a round count can never establish convergence.

**Log every round** in `$TESTCASE_DIR/rounds.md`, one row per round, before starting the next:

| Round | Status | Affected | Decision |
| ----- | ------ | -------- | -------- |

`Affected` names the requirement IDs whose P0/P1 findings the round merged (`—` for none;
`REG` for regression findings with no requirement — they count toward the five-round limit
below, never as one requirement recurring); a literal pipe in any cell is written `&#124;`. `Status` is one of:

* `merged` — findings merged, another round follows.
* `converged` — no P0/P1 finding (P2 wording tweaks may still be applied). Copy the table to
  `$TESTCASE_DIR/reviewed.md`; the loop is over.
* `rebuilt` — went back to the source: re-read the requirement, rebuilt the coverage map and
  redid the affected cases. `Decision` quotes the requirement text that settles it.
* `escalated` — the source does not settle it. `Decision` holds the question for the
  requirement owner; stop until answered, then the next round's `Decision` records the answer.
* `incomplete` — made to stop: the unconverged loop above. `Decision` lists what was left.

**When the same requirement is affected in two `merged` rounds running, go back to the
source** — the spec is ambiguous or a shared cause sits upstream, and another round of patching
cases will not fix it. The next round that is not `incomplete` is `rebuilt` (the text settles
it) or `escalated` (it does not) — never `merged`, and never `converged` either. **Five `merged`
rounds in a row** owe the same visit, whatever they touched.

Never invent an expected result to end the loop (rule 5). Where one reading follows from the
rules the text states, write it and name the assumption in the cell. Where two readings
genuinely have text behind them, freeze the case as `TBD — requirement clarification needed`,
`Automatable: N`, and end the loop `escalated` with a `Decision` naming the case ID and the
question: the run stays paused until the owner answers. Made to stop before the question went
out → `incomplete`, its `Decision` naming the case and the unsent question.

No subagent tool, or a reviewer that died mid-run (rate limit, crash — quote the error in the
table): do pass 2 inline, one lens at a time, re-deriving the coverage map from the requirement
before looking at your table. A killed reviewer is not an empty round.

### 5. Merge the findings

Wait for both reviewer results before writing a verdict. Merge accepted
findings into the live table and append the actual round result to
`rounds.md`. A missing response cannot count as convergence. A changed
draft returns to step 4. Before recording convergence, run diagnostic
case lint on the candidate. If it still flags a REQ, inspect its steps
and expected result. Correct an inaccurate category only when the case
already exercises the claimed risk. Otherwise add a real risk witness
and send the changed draft through review again. Keep the reviewed
snapshot and run the required completion check in step 6.


Append new cases to the same file, plus a section per case:

```text
TC-XXX-0NN
Reason missed in first pass: ...
```

Nothing found → say so plainly: "No additional high-value test cases identified after the second-pass review." Never claim "all cases are covered."

### 6. Count and lint with the script

Do not count rows by hand.

```bash
python3 scripts/summarize.py "$TESTCASES"                                      # counts + lint
python3 scripts/summarize.py "$TESTCASES" --requirements "$GOAL_DIR/reqs.txt"   # missing cases
python3 scripts/summarize.py "$TESTCASES" --csv "$TESTCASE_DIR/out.csv"        # export
python3 scripts/summarize.py --diff "$TESTCASE_DIR/previous.md" "$TESTCASES"
```

**Completion check.** For new reviews first require a successful packet check for the reviewed
draft. Repeat the packet command with the same inputs and predecessor, replacing `--out` with
`--check` against its saved JSON. Then run the full legacy completion command. A pause always uses
the command below even if coverage has gaps. No new artifacts are required to read historical logs.

```bash
python3 scripts/summarize.py "$TESTCASES" --requirements "$GOAL_DIR/reqs.txt" --rounds "$TESTCASE_DIR/rounds.md"
```

Exit `0`: converged and clean. Exit `3`: the loop is paused (`escalated` or `incomplete`) — do
not start step 7; go to step 8 and lead with the pause; the lint it prints is what the pause
leaves open. Exit `1`: fix every reported problem and re-run. It also fails when the table
changed after `reviewed.md` was taken — beyond a reworded title or a step-7 `Y` → `N` flip, move
`rounds.md` and `reviewed.md` aside and review the change in a new loop.

The check verifies the log's shape and transitions and the table against its reviewed copy. It
cannot verify that reviewers ran independently, that a quote supports a decision, or that the
owner said what a `Decision` records — those stay your responsibility.

**Two-way traceability.** The table proves case → requirement; `--requirements` proves the reverse. Feed it the step-1 IDs, one per line (`R1: description` fine, `#` comments skipped) — it names the requirements nothing traces to, a gap no review of the table can see.

**Accepting a gap needs a reason, not silence.** Two checks fail the run: >40% of live cases `Positive`, and a requirement covered by success-path cases only. Where genuinely correct, record it:

```text
<!-- coverage-ok: R7 — L1 is a read-only display field, it has no invalid input -->
<!-- coverage-ok: positive-ratio — feature only renders, every input path belongs to R3 -->
```

No reason = lint error. Stale (requirement gained risk cases, or has no live case) = reported for removal. Rule 6, made checkable.

**Re-running against an updated requirement.** Start a new round log (move `rounds.md` and `reviewed.md` aside). Copy the current table to `$TESTCASE_DIR/previous.md` first, `--diff` afterwards: reports added/changed/newly-`[OBSOLETE]`, **fails** on an ID deleted outright — the mistake that silently breaks downstream tools.

### 7. Implement the automatable cases

The table is the spec; the runnable tests are the other half of the deliverable. Implement every `Automatable: Y` case, unless the user asked for the table only. Start only once step 6's completion check exits 0; for an existing table with no converged round log, write its requirement IDs to `$GOAL_DIR/reqs.txt` (step 1; no requirement → ask for it) and run steps 4–6 on it first. When implementation is done, run the completion check again before step 8.

Use the test framework already in the repo — its runner, its helpers, its fixtures — and put the files where that repo already puts tests. No new dependency, no second harness alongside the existing one. No framework at all: say so and stop here rather than picking one unasked.

**When the work also has to be driven to done**, hand over to the `goalrun` skill in the same run; checkpoint and release if the controller changes: one ledger row per requirement, its `check` running the tests you just wrote, its `deliverable` the file the work ships, and every `Automatable: N` case becoming a `MANUAL:<owner>` row — this table has no owner column, so ask the user who must look rather than naming someone yourself.

**Each test names its case ID**, e.g. `test('TC-DROPDOWN-004 — rejects a 101-character name', ...)`. That ID is the only thing tying the code back to the table; without it the step-6 traceability ends at the file boundary.

The row's Steps and Expected Result are the test body and its assertion. If the code cannot express the row, the row was wrong — fix the row, never let the two drift apart silently.

**Run the suite and report the real output.** A failing test is a finding — a bug in the code under test, or an expected result that contradicts it — never something to delete, skip, or weaken into passing. A `Y` case that turns out to be unimplementable (missing fixture, unscriptable external system) flips to `N` with the reason appended to its Test Case title, e.g. `(not automatable: no payment sandbox)`; no stubs, no skipped tests left behind.

### 8. Report

Lead with how the review loop ended — `converged at round N`, or paused with the owner's question or the findings left — exactly as the completion check printed it. Then give the user: the file path (+ CSV if exported), the script's coverage summary, the test run result and where the tests live, and a `## Remaining Questions / Assumptions` section for anything that blocked confident design.

A case that failed against the current build is a finding, not a footnote: write it up with `references/bug-report.md`, carrying the case ID and its requirement ID.

---

## Rules

**1 — Never generate only happy paths, and never mistake a category for discrimination.** The
script decides, not your read of your own table: >40% `Positive`, or a requirement with no
`Negative`/`Boundary`/`Validation`/`Error`/`Permission` case, fails the lint. But a `Boundary`
row whose input behaves identically under the wrong implementation tests nothing — that is what
`Distinguishes from` is for. Pick the input from the space of **mistakes**, not the space of
inputs.

**2 — Analyze before generating.** Coverage map first, always.

**3 — Two passes, the second independent.** Pass 1 builds; pass 2 attacks. Same context reviewing itself is not a review.

**4 — Risk coverage beats quantity.** 30 cases covering real risks beat 100 repetitive ones.

**5 — Do not invent requirements, and do not manufacture ambiguity either.** Where the text
answers it, derive the value. Where it is silent but one reading follows from the rules it does
state, write that value and name the assumption in the cell. Only where two readings genuinely
have text behind them is it `TBD — requirement clarification needed`, `Automatable: N`, with
the question in step 8. Guessing and over-hedging fail the same way: neither says what it
assumed, and a table half full of `TBD` cannot run.

**6 — Distinguish "not applicable" from "not tested".** N/A needs a why: `Permission: N/A — no authentication/authorization.` Never silently omit. Where the lint would fail on it, put the reason in a `coverage-ok` comment so the next run inherits the decision.

**7 — The table is not the finish line.** Every `Automatable: Y` case ships as a test that actually runs, in the repo's own framework, carrying its case ID.

**8 — A boundary case must be reachable.** Nudging an input by one unit invents states the
system never produces: "one day before three years" is not an anniversary. Preconditions are
derived from the rules — dates and quantities alike — not chosen freely.

**9 — Be adversarial.** "How could this fail even though the happy path works?" drives the second pass.

## Coverage obligations for finite contracts

Before generating cases, review the approved input partitions, boundaries,
combinations, reachable state/action pairs, sequences and failure modes.
Map each mandatory obligation to a witness trace and derive expected
observations from the approved model independently of the implementation.
Use bounded exhaustive checks or seeded longer traces and preserve mismatches
as regression cases. Report scope and counts alongside REQ coverage.
Record each witness as a stable ID, requirement ID, obligation kind and
ordered sequence of valid action IDs. Count executions against the agreed
scope and report omitted cases or unapproved assumptions before sign-off.

For ordinary goalrun specs, draft the finite obligations from the
classified REQs before building tests. Inspect real application entry points
to write an observation-only adapter. It must never return expected results
from the model. Review long histories separately from transition coverage:
identify state-changing prefixes, replays, late events, and boundary/failure
interactions. Add selected higher-order sequences when the source supports
them. Keep nonmodeled checks in the ledger and name any missing evidence.

Shortest paths to observable states collapse histories that can expose
different implementation defects. For each repeatable or idempotent action,
compare zero, one and two accepted repetitions before the next affected
operation. Cross those histories with each relevant context change before
that operation, such as expiry, cancellation, or another actor taking the
released resource. Check that each repetition was actually accepted.
Save these witnesses explicitly, independent of seeded sampling, and
recompute expected observations from the written rules. Record excluded
combinations and deduplicate by input sequence and expected observations.

When lint reports missing risk coverage, add a witness that exercises an
actual limit, rejection or failure for that REQ. Keep the before/after
context and expected affected and unaffected state explicit. For behavior
triggered by a prerequisite becoming true, test immediately before and
after that change, and include an already-consumed or ineligible event
when the source defines it. Relabeling a happy path does not close the gap.

For finite coverage, report authored case rows, generated distinct traces,
and executed traces separately. A table with one row per REQ establishes
only traceability. Before calling the draft ready for review, include
the model and witness manifest, or explicitly mark generation pending.
A parameterized row can reference a reproducible manifest instead of
printing thousands of similar rows. Review the boundary strata, sampled
histories and concrete expected observations behind that row. Keep the
budget, seed and deduplication rule with the manifest.

### Identity and other relational guarantees

For a requirement that an object is reused, compare observations before and
after the action. Find an independent identity witness in the system, such
as an existing object handle, audit event, provider reference or lifecycle
record. A stable owner key, unchanged status or repeated request key does
not establish that the object itself was reused. A useful mutation replaces
the object while preserving the owner and status. Run it against the same
assertion. Test equality of observed identity rather than a particular ID
format unless the source requires one. If no available observation separates
reuse from replacement, record the missing witness and keep the requirement
open. When implementation changes are authorized, add the narrowest reliable
observation and verify that it represents actual allocation.
