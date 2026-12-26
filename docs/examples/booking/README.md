# Last-room booking example

Run from the repository root:

```sh
python3 docs/examples/booking/run_sample.py
```

The script creates a temporary project. The business rules and assumptions
are in [spec.md](spec.md). [model.py](model.py) translates those rules into a
finite table and computes a shortest path to each reachable model state.
[booking.py](booking.py) implements the same business rules using orders and
a fake clock. [adapter.py](adapter.py) only translates implementation
observations; it does not import the reference model.

The script records requirement IDs and testcase rows, generates obligations
and an approved example contract, then calls the real goalrun named-run
`init`, `resume`, ledger lint and whole-run `--verify` entrypoints. The
seed, trace alphabet and witnesses are part of the contract. The two normal
ledger mutations must fail their respective checks before DONE.

## Measured results

- All 2,379 nonempty traces through depth 3 passed on the injected mutant.
- The longer gate rejected the mutant on the checked-in eight-event
  [late capture trace](late-capture.json). A holds, starts payment, retries
  twice and expires. B takes the room. A's late callback charges 200 cents
  instead of 100. The mismatch remains observable even though B keeps the room.
- The repaired implementation passed 3,429 distinct traces and 1,009 declared
  obligations, including 975/975 reachable state/action pairs. The suite
  includes 160 seeded draws, seed 401, with length up to 11. It explicitly
  checks all 28 order-preserving interleavings of six A events and two B
  events, including callback-before-expiry and callback-after-expiry outcomes.
- Finite-model closure proved the invariant on 75 reachable model states.
  Both ledger mutations were caught. Local execution took about five seconds.

The proof concerns the defined model. Longer concrete histories can contain
hidden information absent from the model, as the retry-counter mutation
demonstrates. Serial interleavings exercise externally observable event
orders. They do not exercise simultaneous database writes, process crashes,
isolation levels, or an actual payment provider. Additional defects remain
possible outside the comparisons above.
