"""Force real overlapping PostgreSQL transactions, then inspect committed rows."""

import argparse
from collections import Counter
import selectors
import subprocess
import time

from database import checked, postgres


def session(db):
    return subprocess.Popen(db.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)


def race(db, statements):
    blocker = session(db)
    contenders = []
    try:
        blocker.stdin.write("BEGIN; SELECT id FROM room WHERE id=1 FOR UPDATE;\n")
        blocker.stdin.flush()
        with selectors.DefaultSelector() as watcher:
            watcher.register(blocker.stdout, selectors.EVENT_READ)
            assert watcher.select(5) and blocker.stdout.readline().strip() == '1', 'no barrier lock'
        for index, sql in enumerate(statements):
            tx = session(db)
            contenders.append(tx)
            tx.stdin.write(
                "BEGIN ISOLATION LEVEL READ COMMITTED; SET LOCAL lock_timeout='8s';"
                f" SET LOCAL application_name='booking-race-{index}';\n{sql}\nCOMMIT;\n")
            tx.stdin.flush()
            deadline = time.monotonic() + 5
            while True:
                waiting = db.sql("""SELECT count(*) FROM pg_stat_activity
                    WHERE application_name LIKE 'booking-race-%' AND wait_event_type='Lock';""")
                if waiting == str(index + 1):
                    break
                assert time.monotonic() < deadline, f'only {waiting} contenders reached the barrier'
                time.sleep(0.02)
        assert blocker.communicate('COMMIT;\n', timeout=5)[1] == ''
        answers = []
        for tx in contenders:
            stdout, stderr = tx.communicate(timeout=12)
            answers.append(checked(tx.returncode, stdout, stderr).splitlines()[-1])
        return answers
    finally:
        for tx in [blocker, *contenders]:
            if tx.poll() is None:
                tx.kill()
            tx.communicate(timeout=3)


def read(db):
    return [tuple(row.split('|')) for row in db.sql(
        'SELECT phase,intent,captured,refunded FROM orders ORDER BY guest;').splitlines()]


def event(guest, action):
    return f"SELECT booking_event({guest},'{action}');"


def check_round(db, reverse):
    db.reset()
    assert sorted(race(db, [event(0, 'hold'), event(1, 'hold')])) == ['f', 't']
    assert sum(row[0] == 'held' for row in read(db)) == 1

    db.reset()
    db.sql(event(0, 'hold') + event(0, 'pay'))
    assert sorted(race(db, [event(0, 'capture')] * 2)) == ['f', 't']
    assert read(db)[0] == ('booked', 'paid', '100', '0')

    for action in ('tick', 'cancel'):
        db.reset()
        db.sql(event(0, 'hold') + event(0, 'pay') + event(0, 'tick'))
        statements = [event(0, 'capture'), event(0, action)]
        answers = race(db, statements[::-1] if reverse else statements)
        assert answers == ['t', 't']
        expected = {('closed', 'refund_due', '100', '0')}
        if action == 'tick':
            expected.add(('booked', 'paid', '100', '0'))
        assert read(db)[0] in expected
        if action == 'tick':
            expiry_outcome = read(db)[0][0]

    assert sorted(race(db, [event(0, 'refund')] * 2)) == ['f', 't']
    assert read(db)[0] == ('closed', 'refunded', '100', '100')
    return expiry_outcome


def race_mutant(db):
    db.reset()
    # Intentionally decide before locking. Both sessions read empty inventory
    # while the barrier is held. The transaction then uses that stale decision.
    commands = [
        r"""SELECT NOT EXISTS (SELECT FROM orders WHERE phase IN ('held','booked')) AS free
        \gset
        SELECT id FROM room WHERE id=1 FOR UPDATE;
        \if :free
        """ + f"UPDATE orders SET phase='held',deadline=2 WHERE guest={guest};\n"
        r"""SELECT true;
        \else
        SELECT false;
        \endif"""
        for guest in range(2)
    ]
    assert race(db, commands) == ['t', 't']
    assert sum(row[0] == 'held' for row in read(db)) == 2, 'race control did not overbook'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rounds', type=int, default=8)
    args = parser.parse_args()
    assert args.rounds > 0
    started = time.monotonic()
    with postgres() as database:
        print(database.sql('SHOW server_version; SHOW default_transaction_isolation;'), flush=True)
        outcomes = Counter(check_round(database, reverse=bool(round_index % 2))
                           for round_index in range(args.rounds))
        if args.rounds >= 2:
            assert set(outcomes) == {'booked', 'closed'}, outcomes
        print(f'Capture versus expiry committed outcomes: {dict(outcomes)}')
        race_mutant(database)
    print(f'{5 * args.rounds}/{5 * args.rounds} overlapping races passed; stale-read mutant overbooked')
    print(f'Elapsed {time.monotonic() - started:.2f}s; container removed.')
