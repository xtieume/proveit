# Booking acceptance matrix

The finite contract covers one room and two orders. The PostgreSQL and browser
examples add extension, idempotent HTTP retries and January form bounds. Prices,
clock, guests and dates are all synthetic. Dates are validated at the boundary
but all valid dates represent the same January inventory slot in this fixture.

| Requirement | Cases and oracle | Completion |
| --- | --- | --- |
| REQ-UI Layout and interaction | desktop and mobile width, screenshots, keyboard focus, date/guest boundaries, pending and status announcements | both viewports and every assertion pass |
| REQ-HOLD Inventory and lifecycle | two buyers, stale tab, double click, reload/back, extend, expire, retry after response loss | observed UI, API and committed DB state agree |
| REQ-MONEY Payment and idempotency | premature, duplicate and late capture/refund, cancellation, retry, request ID conflict | correct API outcomes and committed 100-cent ledger |
| REQ-RACE Concurrent operations | hold/hold, capture/capture, capture/expire, capture/cancel, refund/refund | two concurrent transactions witnessed per schedule, both outcomes and the committed rows verified |
| REQ-ROLLBACK Atomicity | SQL rollback after accepting a hold, subsequent successful hold | separate DB connection observes both rollback and recovery |
| REQ-CONTROL Positive detection | broken UI width, bypassed API bounds, stale-read overbooking, long-history overcharge | each selected defect is observed by its check before final pass |

The finite model uses full depth-three input exploration, reachable model
transitions, selected interleavings, seed and explicit regression witnesses.
The PostgreSQL race test repeats every defined pair. The browser test runs a
fixed matrix on two viewport profiles and validates selected disruptions.
Stop when every declared check passes and every selected mutant is detected.

The sample omits real calendar inventory, identity/auth, distributed processor
delivery, provider failures outside the tested schedules, and crash durability.
Mobile viewport is headless Chromium emulation. Passing says nothing about
other browser engines, screen readers or physical mobile input.
