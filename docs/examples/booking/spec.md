# Last-room booking contract, version 1

Two customers A and B compete for one room. Each has one order and one payment
intent. Price is 100 cents. The deterministic clock advances only on tick.
A hold expires after two ticks. Payment retries reuse the same intent.

- Hold succeeds once per customer when the room is free. Pay starts a pending
  intent for a held order. Retry succeeds only while that intent is pending.
- A success callback for a pending intent captures 100 cents exactly once.
  It confirms an active hold. If the order was canceled or expired, it queues
  a refund and never takes back the room. A callback before pay is rejected.
- Cancel releases a held or confirmed room. A cancellation of a captured order
  queues a refund. An expiry releases the hold and preserves a pending intent.
- A refund callback completes a queued refund once. Premature and duplicate
  capture/refund callbacks leave the observable state and balances unchanged.
- Return accepted/rejected, remaining hold lifetime, booking status, intent
  status, captured amount and refunded amount for each customer after each step.

The model covers serial event deliveries across both customers. Ticks model fake
clock expiry, not wall-clock ops. Callback success and refund are the only PSP
events. Retries reuse identity. Multiple payment intents, process crashes,
durability, thread races, and genuine concurrent transactions are out of scope.
