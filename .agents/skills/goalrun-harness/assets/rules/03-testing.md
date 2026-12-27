---
description: Test design
---
# Test design

Map each requirement to observable checks. Exercise valid input, invalid input, boundaries and relevant state transitions. Record skipped cases and missing runners separately.

- When behavior changes, run a focused assertion before implementation and the applicable suite afterward.
- Stop if the runner discovers zero cases, a fixture fails during setup or the assertion misses the fault.
- Record the requirement ID, command, case count and observed failure and recovery.
- For example, test a quantity limit at the limit and one above it. Confirm rejection leaves stock unchanged.
