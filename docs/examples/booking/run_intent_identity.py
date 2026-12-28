"""Check retry identity using stored observations and a same-customer mutant."""

from pathlib import Path
import tempfile

import database


def observe(db):
    def event(action, request):
        return db.sql(f"SELECT booking_event(0, '{action}', '{request}');")

    def snapshot():
        return db.sql("SELECT guest, intent, intent_identity FROM orders WHERE guest=0;")

    assert event('hold', 'hold') == 't'
    assert event('pay', 'pay') == 't'
    before = snapshot()
    assert before.startswith('0|pending|') and before.split('|')[-1]
    assert event('retry', 'retry-1') == 't'
    first = snapshot()
    assert event('retry', 'retry-2') == 't'
    return before, first, snapshot()


def main():
    source = (database.HERE / 'postgres.sql').read_text()
    with database.postgres() as db:
        before, first, second = observe(db)
        assert before == first == second, (before, first, second)
        print(f'Original: {before}, {first}, {second}')

    marker = "ELSIF action = 'retry' AND target.intent = 'pending' THEN\n        NULL;"
    mutant = source.replace(marker, marker.replace(
        'NULL;', "UPDATE orders SET intent_identity = nextval('payment_intent_identity') WHERE guest = who;"))
    assert mutant != source
    with tempfile.TemporaryDirectory() as tmp:
        original_here = database.HERE
        try:
            database.HERE = Path(tmp)
            (database.HERE / 'postgres.sql').write_text(mutant)
            with database.postgres() as db:
                before, first, second = observe(db)
        finally:
            database.HERE = original_here
    assert before != first and first != second, (before, first, second)
    assert {value.rsplit('|', 1)[0] for value in (before, first, second)} == {'0|pending'}
    print(f'Mutant detected: {before}, {first}, {second}')


if __name__ == '__main__':
    main()
