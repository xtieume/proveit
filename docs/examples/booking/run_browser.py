"""Run the browser matrix against one temporary real API and database."""

from contextlib import contextmanager
from pathlib import Path
import argparse
import json
import os
import subprocess
import threading
import time

from database import HERE, postgres
import web


@contextmanager
def serving(factory, db):
    with factory(db) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}'
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with postgres() as database:
        print(database.sql('SHOW server_version; SHOW default_transaction_isolation;'), flush=True)
        with serving(web.run_server, database) as url:
            subprocess.run(['node', str(HERE / 'browser.mjs'), url, str(args.output.resolve())],
                           env={**os.environ, 'BOOKING_DB_COMMAND': json.dumps(database.command)},
                           check=True, timeout=90)

        # Replay the same API assertion on a real server with the upper-bound
        # guard deliberately widened, then tear that server down.
        database.reset()
        source = Path(web.__file__).read_text()
        mutant = source.replace('date(2027, 1, 31)', 'date(2027, 2, 1)')
        assert mutant != source
        namespace = {}
        exec(compile(mutant, '<booking-api-mutant>', 'exec'), namespace)
        with serving(namespace['run_server'], database) as url:
            subprocess.run(['node', str(HERE / 'browser.mjs'), url, str(args.output.resolve()),
                            '--api-mutant'], check=True, timeout=20)
    print(f'Browser matrix completed in {time.monotonic() - started:.2f}s; container removed.')
