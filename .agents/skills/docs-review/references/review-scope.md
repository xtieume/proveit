# Record independent coverage

Use for new Mode A reports and spec-only requirement extraction. Keep artifacts in
the selected review directory. Run commands from the workspace root with
CHECK pointing at this skill's scripts/check_scope.py. Freeze local copies of
remote inputs. Recheck the source inventory and version before each handoff.

1. The controller and a fresh reviewer independently decompose the same original
   sources. Run their work in parallel. The reviewer first saves a source-only
   map before seeing the draft. Reconcile missing clauses, boundaries and false
   assumptions against citations. Keep the two maps and disagreements. Count this
   as one full pass when the same reviewer then audits the draft. Count every
   extra dispatch, including failed ones, separately.
2. Freeze the draft as scope-1.json. Include every source and the inventory
   snapshot in sources. Give every active ID a claim, its evidence, verdict or
   interpretation, and all IDs it depends on. Include boundary and failure
   clauses. Do not put generated reports or changing logs in sources.
   For example:

   ```json
   {"sources":["spec.md","manual.md"],"rows":{
     "REQ-A":{"claim":"A hold expires after two ticks","citation":"spec.md:3","verdict":"Covered"},
     "REQ-B":{"claim":"Late payment never restores a hold","citation":"spec.md:7","depends":["REQ-A"]}
   }}
   ```

3. Run the planner. Hand the reviewer the plan, relevant original sources and
   rows without previous reasoning. Ask for a citation per finding, and
   independently recompute changed decisions. Include newly discovered IDs
   in the next scope. Assign each finding to the affected existing row. An
   omitted requirement without a parent demands a full rebuild. Save runner
   output, reviewer identity and raw findings alongside the normalized result.

   ```sh
   python3 "$CHECK" scope-1.json > plan-1.json
   python3 "$CHECK" scope-1.json --review review-1.json > round-1.json
   ```

   `review-1.json` must identify the exact snapshot from plan-1.json and
   include all reviewed IDs, material findings and blocked decisions:

   ```json
   {"snapshot":"<digest>","reviewed":["REQ-A","REQ-B"],"findings":["REQ-A"],"blocked":[]}
   ```

4. On exit 1 inspect state. For revise, merge supported findings. For blocked,
   preserve alternative readings and ask only about decisions required for
   acceptance. Continue unaffected work separately. For rebuild, stop retrying
   unchanged rows. Identify the missing source or common cause and reconstruct
   scope. Exit 2 means invalid input or stale review. Never count either exit
   as approval. Keep each record immutable and use a new filename per attempt.

   ```sh
   python3 "$CHECK" scope-2.json --previous round-1.json > plan-2.json
   python3 "$CHECK" scope-2.json --previous round-1.json --review review-2.json > round-2.json
   ```

5. The planner requires full review after a source or ID set change. Otherwise
   it expands changed rows through dependent rows. Supply --full to both
   commands after an inventory, interpretation policy or dependency assumption
   changes, incomplete evidence, missing reviewer records or a rebuild.
   A reuse result saves a dispatch only with the prior complete record and
   unchanged inputs. Planning exit 0 is never a fresh review. Only a completed
   converged record plus normal report checks can close the audit. The seal
   detects accidental edits. It cannot authenticate a reviewer or prove a
   missing clause was found.

Keep step 4's stop rules across rebuilds. If a rebuilt review repeats a
material finding on the same evidence, escalate that cause immediately.
A new log never grants another budget to retry an unchanged failure. Count full and delta passes separately, plus automatic
checks, reviewer calls and unresolved IDs. Compare costs only for equal inputs
and acceptance criteria. For spec-only work the comparison stays N/A, and
open decisions remain visible even when all other interpretations agree.
