# Runs, handoff, and reports

Each goal is stored as a named run under `.testcases/runs/<id>/`, outside git. The test case table enters the repository only if you name a path explicitly.

## Continue across agents

Another agent in the same workspace can take over an in-progress run using a lease token:

```bash
GOALRUN=.agents/skills/goalrun/scripts/goalrun.py
python3 "$GOALRUN" init export-v1 --goal "Ship CSV export" --spec spec.md   # before any edit
python3 "$GOALRUN" resume export-v1 --owner agent-a   # copy the JSON token into TOKEN
python3 "$GOALRUN" checkpoint export-v1 --token "$TOKEN" --phase build --next "Implement TC-EXP-004"
python3 "$GOALRUN" release export-v1 --token "$TOKEN" --note "Continue TC-EXP-004"
python3 "$GOALRUN" resume export-v1 --owner agent-b   # receives a new token
```

The new owner reruns whole-ledger `--verify` before reporting done. Editing source, spec, tests, or the test case table marks any prior proof stale.

See [How these skills work §5](how-it-works.md#5-independent-runs-and-agent-handoff) (Vietnamese: [§5](how-it-works.vi.md#5-run-độc-lập-và-bàn-giao-giữa-agent)) and [run context](../.agents/skills/goalrun/references/run-context.md) for lease semantics, fingerprinting, and crash recovery.

## Reports and evidence

Every ledger execution is appended as `R1`, `R2`, … in the run's `history.jsonl`. One command compiles that history into a standalone HTML report with no model involved: overall verdict, latest run diffed against the previous run, timestamps for every run, rows needing attention, and a filterable table of all rows.

```bash
python3 "$GOALRUN" report export-v1                   # English page in .testcases/runs/export-v1/
python3 "$GOALRUN" report export-v1 --lang vi         # any language; requirement text from a translation cache
python3 "$GOALRUN" report export-v1 --evidence        # with screenshots, videos, logs; exit 1 when any is missing
python3 "$GOALRUN" evidence export-v1                 # what each test case has and lacks
```

Evidence covers any artifact type declared in the `Evidence` column of `testcases.md` (`IMG`, `VID`, `LOG`, `API`, `FILE`, `PDF`, …). Tests write artifacts into `$GOALRUN_ARTIFACTS`; hovering a thumbnail in the HTML report compares the previous run and the current run side by side.

See [goalrun/references/report.md](../.agents/skills/goalrun/references/report.md) for report options and translation caches.
