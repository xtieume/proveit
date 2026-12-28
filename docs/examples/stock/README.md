# Stock coverage example

A single serial stock counter starts with two units available, zero held.
Hold and release take either one or two units. Accept a command only when
the resulting held count is between zero and two. Reject it without mutation
otherwise. Each trace starts from the initial state.

From the repository root, run:

```sh
python3 .agents/skills/goalrun/scripts/contract_coverage.py docs/examples/stock/stock.contract.json
```

There are 84 exhaustive traces of length one through three (4 + 16 + 64),
plus seeded longer samples. The 12 reachable state/action pairs include
rejections. Holding one, rejecting a request for two, then releasing one
must end at zero. A stale rejection flag can break that trace even when
isolated transitions pass. Observe both acceptance and the state after each
step. Rejecting out-of-domain quantities would need separate obligations
and a corresponding expanded input alphabet.

## Use in a named run

Pass an explicit JSON file ending in `.contract.json` as the named run's
`--spec`. Existing text specs continue through the ordinary workflow.
Record the version, source, human approval reference, assumptions,
precondition and postcondition. The approval field is provenance supplied
by the controller, not authentication. Validate the transition model and
allowed states against that source before collecting test evidence.

List mandatory witness traces in `obligations` for partitions, boundaries,
selected combinations, transitions, sequences and failure modes. Give each
witness a stable ID and a req matching the named run requirements. Derive
the list independently from the spec before case generation. Missing
categories or reachable transition coverage fail lint. The gate cannot
infer omitted business distinctions from prose. The initial state, action
alphabet, bound and explicit witnesses define the test denominator.
Deliberately model error returns as transitions where callers can make the
request. Review any exclusions and any changed witness list with the spec.

The checker is an argv array. Its adapter reads an array of traces on stdin
and returns a nested array of exact observations, one per operation, with
`next` and boolean `accept`. Execute the application from a fresh fixture
for each trace. Keep the adapter independent of the implementation and
declare SHA-256 digests for the entrypoint and any checker helpers or
fixtures it reads. Review new hashes before accepting changed checker
behavior. Goalrun's ordinary ledger mutations remain required; use a
rejection-history defect as one selected mutation for this example.

TESTED means the adapter matched the model on the reported traces. COVERED
counts declared obligations and reachable state/action pairs. EXHAUSTIVE
means every word over the declared alphabet through the reported bound
was tested. PROVEN applies only to the stated finite-model invariant. The
checker computes reachable-state closure and checks membership in the
invariant set, which covers arbitrary-length paths in that model.
The adapter comparisons do not establish that the implementation refines
the model at arbitrary lengths, under concurrency, or outside the alphabet.
