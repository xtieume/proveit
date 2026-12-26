# Diagnose missing observations and regressions

From the workspace root, point `GOALRUN` at the installed `scripts/goalrun.py`.
These commands read the named run and print JSON. They never execute the ledger,
grant a waiver or change proof. Exit 0 means the diagnosis was produced.

## Before expanding a test suite

Take two independent readings for the same input, one from the intended behavior
and one from a deliberately incorrect variant. Pick fields needed to distinguish
them. Use stable, non-sensitive values. Save the observations outside tracked
inputs, for example in the run's evidence directory as `probes.json`:

```json
{
  "REQ-ID": {
    "fields": ["guest", "intent"],
    "correct": {"guest": "A"},
    "wrong": {"guest": "A"}
  }
}
```

```sh
python3 "$(dirname "$GOALRUN")/diagnose.py" "$RUN" --probes ".testcases/runs/$RUN/evidence/probes.json"
```

Here `missing` identifies `intent`. Add independent instrumentation and repeat.
If both readings include an intent but `different` is empty, the pair still
cannot separate the behaviors. Once distinguishable, assert the observed
difference and verify against a real break. The file only describes supplied
readings. It cannot establish that the application produced them, or decide
an unspecified business rule. A successful probe is never proof.

## After checks

```sh
python3 "$(dirname "$GOALRUN")/diagnose.py" "$RUN"
python3 "$(dirname "$GOALRUN")/diagnose.py" "$RUN" --since 1
```

Compare the latest recorded command with the preceding one or a specific
earlier history number in the same run. Pick a known good verification with
`--since` when measurements or subset checks intervene.

1. Resolve stale inputs and history gaps first. `unmeasured` is scoped to the
   latest command. `missing_artifacts` lists the row, case and missing kind.
2. Use `actions` to select a row. Two identical non-passing statuses on unchanged
   consecutive inputs are a prompt to change approach. Inspect the logs to
   distinguish different causes before opening another review.
3. Review `comparison.removed` and `lost_case_links` (case-insensitive requirement
   IDs that lost their last case). `changed` reports changed table columns under
   stable case IDs. A wording change alone does not establish a behavior change.
4. `escaped` means a previously verified row now passes under the same declared
   break. Preserve the shortest reproducing sequence as a stable case. A changed,
   missing or untested break is `not_reverified`. Historical records predating
   field and break digests give `untracked` or `mutation_history_available: false`.
5. Run targeted checks after repair. Always finish with the ordinary whole-ledger
   verification. An empty action list cannot replace it.
