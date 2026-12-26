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
and an approved example contract. It initializes the named run from the
ordinary `spec.md`, attaches the generated plan through `coverage-plan`,
then calls ledger lint and whole-run `--verify`. This deterministic replay
uses the checked-in example oracle and should not be counted as a blind
measurement of agent-generated case quality. The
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

## Real browser, API and database

See [the acceptance matrix](matrix.md) for the denominator, stop conditions
and exclusions. The sample uses one disposable PostgreSQL container with
no published database port. Docker, a local `postgres:17-alpine` image, Node,
Playwright and a Chromium executable are required for this extension.
The scripts neither pull images automatically nor install packages.
The server binds only to loopback and represents a synthetic payment provider
through its callback API. Run the app with `python3 docs/examples/booking/web.py`
and open the printed address. Use `?guest=1` for the other guest.

```sh
python3 docs/examples/booking/run_concurrency.py --rounds 8
BOOKING_CHROME='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' \
  python3 docs/examples/booking/run_browser.py /tmp/booking-evidence
BOOKING_CHROME='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' \
  python3 docs/examples/booking/run_system.py /tmp/booking-system-evidence
```

When Playwright's default Chromium is installed, omit `BOOKING_CHROME`.
The system runner copies the fixture into a temporary sibling project and
uses goalrun init, resume, lint and verify. It executes the browser and DB
test commands through ledger rows and checks that layout and SQL mutations
turn the corresponding row red.

### Measured browser and PostgreSQL results

- PostgreSQL **17.12, READ COMMITTED**. Eight rounds passed all **40/40**
  overlapping transaction pairs. Before releasing the gate, a third
  connection observed both named contenders in `pg_stat_activity` with
  `wait_event_type = 'Lock'`. The independent post-commit read checked
  business outcomes and money. Payment vs expiry exercised both orderings
  (four booked, four closed). SQLSTATEs 55P03, 40001 and 40P01 are reported
  distinctly as retryable lock/serialization errors, and none occurred in
  the successful run. The deliberate read-before-lock mutant committed two
  holds and was detected. The run took 15.93 seconds.
- A first initialization hit the image entrypoint's temporary Unix-socket
  server during bootstrap; that server disappeared before reading the
  schema. Switching readiness and client checks to container-local TCP
  made readiness refer to the final server. Runs after that correction
  started from clean containers and removed them after the test.
- Browser **2/2** profiles passed the layout, keyboard/focus, loading,
  validation, stale tab, hold and payment lifecycle, and rollback groups.
  Dimensions were 1280×900 and 390×844. The two-page flow tested old
  inventory after a hold had committed. A Playwright route forwarded a
  real POST to PostgreSQL, discarded its committed response and verified a
  retry reused the original request key without a second mutation. The
  browser run took 14.80 seconds.
- The UI overflow control was detected in **2/2** profiles. The API rejected
  an out-of-month date with 400 and the mutated API accepted it with 200.
  The database stale-read and model history controls also produced the
  documented counterexamples. These controls exercise selected failure
  shapes; there is no claim of finding all defects outside the matrix.

Visually inspected screenshots are in [evidence](evidence/). They capture
[desktop availability](evidence/desktop-available.png),
[desktop refund](evidence/desktop-refunded.png),
[mobile availability](evidence/mobile-available.png), and
[mobile refund](evidence/mobile-refunded.png).

The named system replay completed with both ledger rows PASS, both mutations
VERIFIED and DONE. The passing browser check took 14.06 seconds and the
passing PostgreSQL race check took 15.99 seconds. Browser evidence was
captured using Chrome 159.0.8154.113 in headless mode with Playwright 1.65.2,
Node 22.14.0 and Python 3.13.6. The extended browser and PostgreSQL commands
are local integration checks; the ordinary CI sample runs the dependency-free
finite model.

## Ordinary-spec coverage handoff

Run `python3 docs/examples/booking/run_sample.py --report /tmp/booking-report.md`
to replay case lint, ledger draft validation, ordinary-spec plan attachment,
ledger lint, mutation checks and report export. The finite oracle in this
replay is a known fixture. An independent blind exercise started from the
original prose spec and application code, with that fixture withheld.

The first frozen generation had 2,533 cases and 2,494 distinct sequences and
expected observations, of which 310 came from exhaustive and seeded generation.
The second had 2,535 cases, 2,496 distinct and 30 explicit history combinations
separate from exhaustive and seeded generation. The sets shared 2,366 cases
after vocabulary normalization. The second added 130 and dropped 128, with
no dropped trace among the first plan's declared obligation witnesses.
The first set missed the retry-and-late-capture mutant. The second set caught
it in four traces when replayed against the Python implementation. Its
eight-event witness is a prefix of a longer case that also tests duplicate
delivery and refunds.

The second blind PostgreSQL replay matched 343 cases strictly and 2,496 after
mapping the expected canceled and expired labels to the database's closed
phase. The 2,153 strict differences were 871 cancellation-only, 810
expiry-only and 472 containing both. SQL acceptance, quantities and balances
matched after normalization. The adapter reads the real phase and does not
infer the cause of closure. Distinguishing those causes in exposed state
remains unverified. Separate PostgreSQL controls still caught an order that
closed one tick too soon and an order that stayed held after cancellation.
These blind SQL results do not measure browser or transaction races.

### Payment intent identity

The prose specifies reuse on retry without prescribing a physical identifier.
The original PostgreSQL fixture stores the customer key and intent phase,
which cannot distinguish replacement with the same phase under the same key.
The instrumented fixture records an opaque allocation identity when pay
creates the intent. Retry preserves that allocation. Identity is available
through the SQL order row and the existing order snapshot. It is separate
from delivery request IDs and does not imply a real payment provider.

Run `python3 docs/examples/booking/run_intent_identity.py`. It compares fresh
SQL observations after pay and two accepted retries, then repeats against
a temporary SQL fixture that allocates a replacement on each retry while
preserving customer, phase and acceptance.
