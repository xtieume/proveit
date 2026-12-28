CREATE TABLE room (id integer PRIMARY KEY, clock integer NOT NULL);
INSERT INTO room VALUES (1, 0);
CREATE SEQUENCE payment_intent_identity;
CREATE TABLE orders (
    guest integer PRIMARY KEY CHECK (guest IN (0, 1)),
    phase text NOT NULL DEFAULT 'new',
    deadline integer NOT NULL DEFAULT 0,
    intent text NOT NULL DEFAULT 'none',
    intent_identity bigint,
    captured integer NOT NULL DEFAULT 0,
    refunded integer NOT NULL DEFAULT 0,
    CHECK (refunded BETWEEN 0 AND captured AND captured BETWEEN 0 AND 100)
);
INSERT INTO orders (guest) VALUES (0), (1);
CREATE TABLE requests (
    id text PRIMARY KEY, guest integer NOT NULL, action text NOT NULL, accepted boolean NOT NULL
);

CREATE FUNCTION booking_event(who integer, action text, request_id text DEFAULT NULL)
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE
    now_tick integer;
    target orders%ROWTYPE;
    previous requests%ROWTYPE;
    accepted boolean := true;
BEGIN
    SELECT clock INTO STRICT now_tick FROM room WHERE id = 1 FOR UPDATE;
    IF request_id IS NOT NULL THEN
        SELECT * INTO previous FROM requests WHERE id = request_id;
        IF FOUND THEN
            IF previous.guest <> who OR previous.action <> action THEN
                RAISE EXCEPTION 'request id reused for another operation' USING ERRCODE = '22023';
            END IF;
            RETURN previous.accepted;
        END IF;
    END IF;
    IF action = 'tick' THEN
        UPDATE room SET clock = clock + 1 WHERE id = 1;
        UPDATE orders SET phase = 'closed' WHERE phase = 'held' AND deadline <= now_tick + 1;
    ELSE
        SELECT * INTO STRICT target FROM orders WHERE guest = who;
    END IF;
    IF action = 'tick' THEN
        NULL;
    ELSIF action = 'hold' AND target.phase = 'new'
       AND NOT EXISTS (SELECT FROM orders WHERE phase IN ('held', 'booked')) THEN
        UPDATE orders SET phase = 'held', deadline = now_tick + 2 WHERE guest = who;
    ELSIF action = 'extend' AND target.phase = 'held' THEN
        UPDATE orders SET deadline = now_tick + 2 WHERE guest = who;
    ELSIF action = 'pay' AND target.phase = 'held' AND target.intent = 'none' THEN
        UPDATE orders SET intent = 'pending',
            intent_identity = nextval('payment_intent_identity') WHERE guest = who;
    ELSIF action = 'retry' AND target.intent = 'pending' THEN
        NULL;
    ELSIF action = 'capture' AND target.intent = 'pending' THEN
        UPDATE orders SET captured = 100,
            phase = CASE WHEN target.phase = 'held' THEN 'booked' ELSE 'closed' END,
            intent = CASE WHEN target.phase = 'held' THEN 'paid' ELSE 'refund_due' END
        WHERE guest = who;
    ELSIF action = 'cancel' AND target.phase IN ('held', 'booked') THEN
        UPDATE orders SET phase = 'closed',
            intent = CASE WHEN target.intent = 'paid' THEN 'refund_due' ELSE target.intent END
        WHERE guest = who;
    ELSIF action = 'refund' AND target.intent = 'refund_due' THEN
        UPDATE orders SET intent = 'refunded', refunded = 100 WHERE guest = who;
    ELSE
        accepted := false;
    END IF;
    IF request_id IS NOT NULL THEN
        INSERT INTO requests VALUES (request_id, who, action, accepted);
    END IF;
    RETURN accepted;
END
$$;
