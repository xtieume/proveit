# Independent scope and change review

## Before cases

Freeze the exact source in SOURCE (for multiple files use a stable bundle including paths and contents).
Run two independent source-only passes in parallel, one deriving required outcomes and one deriving failure
paths. Neither sees the other's map, implementation, prior notes or case draft. Reuse assigned REQ IDs.
Ask each to return every obligation with its source location, risk and observable result. Count this pair
as a scope round even if it agrees. If the host lacks reviewers, disclose the step-4 fallback.

Merge by behavior. Preserve both maps and record exclusions with reasons. Keep competing readings
as open questions. Do not infer expected outcomes from the application. Save the frozen denominator as
`$TESTCASE_DIR/scope.tsv` with three tab-separated columns, no header, one row per obligation:

```text
O-1	R1	§2 Reserve final unit accepts exactly one buyer
O-2	R1	§2 Second buyer receives refusal with stock unchanged
```

Use existing contract IDs where available. Include every listed REQ. Keep the detailed model and traces
with the run. When an obligation changes, preserve the prior file and reopen scope. Never shrink the
denominator to match the draft.

## Before each case review

Link each obligation to live case IDs in `$TESTCASE_DIR/witnesses.tsv`, two tab-separated columns,
no header. Repeat an obligation for distinct cases. A case may cover multiple obligations.

```text
O-1	TC-STOCK-001
O-2	TC-STOCK-002
```

Run both checks on the complete table. Fix mechanical gaps together before spending a reviewer round.
Run available behavioral checks and seeded faults in isolation. Keep their inputs, outputs and detection
results. Mark checks that require step 7 as pending. A successful link check proves traceability only.

```bash
python3 scripts/summarize.py "$TESTCASES" --requirements "$GOAL_DIR/reqs.txt"
python3 scripts/review_scope.py --source "$SOURCE" --requirements "$GOAL_DIR/reqs.txt" \
  --scope "$TESTCASE_DIR/scope.tsv" --witnesses "$TESTCASE_DIR/witnesses.tsv" \
  --cases "$TESTCASES" --out "$TESTCASE_DIR/pass1.json"
```

For each subsequent draft supply `--previous "$TESTCASE_DIR/pass1.json"` and a fresh output name
such as `pass2.json`. Always use the immediate predecessor from this review. Never overwrite a snapshot.
If the source, requirements or obligations change, the script selects full review. It rejects any
previously seen draft in the chain. Stop the loop on a repeat, diagnose the shared cause and record
`incomplete` or `escalated`. Never restart just to clear history. If only external evidence changes,
retain the old chain, record its invalidation reason and start full review against the new evidence.

## Send the packet

Start with full independent case review. For later drafts, the JSON `review` list contains the changed
cases and every case connected through shared requirements in either revision. Expand it for shared
state, common inputs, dependent requirements and unresolved findings. Use full review if uncertain,
after a rebuild, or when an oracle, fixture, adapter or generated trace set changes. Send both roles
the same current slices and relevant sources, without past rationales. Preserve the full table for
cross-checking duplicate and omitted cases. Keep the previous verdicts only outside the impact set.

Record packet name, review scope and reviewer outputs alongside the existing rounds log. Count source
rounds, case rounds (full and targeted), individual reviewer calls, lint retries and case rows examined
separately. Compare like-for-like workloads and report unresolved risks and execution gaps. Do not
claim fewer rounds from replay or fewer rows alone.
