# Finite contract coverage

Initialize a named run with `--spec path/to/name.contract.json`. Ask the
decision owner to settle ambiguous rules, model assumptions, and required
coverage before collecting test evidence. An explicit contract is opt-in.
Existing runs with plain specs use the ordinary ledger workflow.

## Contract fields

| Field | Meaning |
| --- | --- |
| `version`, `source`, `approved_by` | Version and source of the requirements, plus the recorded human decision or approval reference |
| `assumptions`, `precondition`, `postcondition` | Operating scope, input conditions and guarantees, including rejection behavior |
| `states`, `initial`, `actions` | Arrays of unique state and action IDs, plus the initial state ID |
| `transitions` | An object keyed by state ID, then action ID. Every cell has a `next` state ID and boolean `accept`. For a rejected no-op, `next` equals the current state |
| `invariant` | A human-readable `statement` and `allowed_states` array of state IDs that satisfy it |
| `depth`, `seed`, `samples`, `sample_depth` | Exhaustive bound from 1 to 12, integer seed, sample count from 0 to 10,000, and maximum sampled length when sampling is enabled. Exhaustive enumeration is capped at 100,000 traces |
| `obligations` | Objects with `id`, `req`, `kind`, and nonempty `trace` array of action IDs. Include `partition`, `boundary`, `combination`, `transition`, `sequence`, and `failure` witnesses |
| `checker`, `checker_sha256` | Command argv with a workspace-relative adapter path at index 1, and an object mapping that entrypoint and its checker dependencies to their SHA-256 digests |

For a locked/unlocked latch, a rejected `open` from `locked` is
`{"next":"locked","accept":false}`. Define each boundary, failure and
history-sensitive sequence as a witness before writing the adapter.
Map each witness to an active named-run REQ. Choose state IDs that carry the
observable data your comparison needs. Neither this format nor the tool can
infer a rule omitted from the written contract. Keep the source and approval
references inspectable and review any change to the model or checker pins.

## Adapter protocol and verification

The runner writes one JSON array of traces to stdin. Each trace is an array
of action IDs. Start from a fresh fixture for each trace, drive the system
under test and return one JSON array of observed traces. Each observed trace
has an object with `next` and boolean `accept` for every step. Return the
actual observations. The runner computes the expected steps independently
from the transition table and reports the input and mismatch on failure.

Use a trusted workspace and a reviewed adapter. The approval field records
provenance and does not authenticate an approver. The controller owns the
command and pins. Recheck the pins when adapter or fixture semantics change.

Run `--lint-ledger` to check declaration and trace reachability, then run
whole-ledger `--verify` to compare the adapter observations. The normal
ledger mutations are still required. A real defect that passes a selected
mutation or falls outside the declared traces calls for a new witness.

- **TESTED** reports the number of observed traces matching the model.
- **COVERED** reports declared obligations and reachable state/action pairs.
- **EXHAUSTIVE** reports all input sequences through the stated finite depth.
- **PROVEN** reports only the invariant of the declared finite model.
  The checker computes reachable-state closure and tests membership in the
  invariant set. This covers arbitrary-length paths of that model. It
  establishes no implementation equivalence outside the adapter comparisons.
