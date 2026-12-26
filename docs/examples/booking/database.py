"""Isolated PostgreSQL container and independent psql sessions for the example."""

from contextlib import contextmanager
from pathlib import Path
import os
import subprocess
import time
import uuid

HERE = Path(__file__).resolve().parent


@contextmanager
def postgres():
    name = 'proveit-booking-' + uuid.uuid4().hex[:12]
    image = os.environ.get('BOOKING_POSTGRES_IMAGE', 'postgres:17-alpine')
    subprocess.run(['docker', 'run', '--pull=never', '--rm', '-d', '--name', name,
                    '-e', 'POSTGRES_HOST_AUTH_METHOD=trust', image],
                   check=True, stdout=subprocess.DEVNULL, timeout=30)
    db = Database(name)
    try:
        deadline = time.monotonic() + 30
        while True:
            ready = subprocess.run(['docker', 'exec', name, 'pg_isready', '-h', '127.0.0.1', '-U', 'postgres'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            if ready.returncode == 0:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError('PostgreSQL did not start')
            time.sleep(0.1)
        db.sql((HERE / 'postgres.sql').read_text())
        yield db
    finally:
        subprocess.run(['docker', 'rm', '-f', name], check=True,
                       stdout=subprocess.DEVNULL, timeout=15)


class Database:
    def __init__(self, name):
        self.command = ['docker', 'exec', '-i', name, 'psql', '-h', '127.0.0.1', '-U', 'postgres',
                        '-XqAt', '-v', 'ON_ERROR_STOP=1', '-v', 'VERBOSITY=verbose']

    def sql(self, text):
        result = subprocess.run(self.command, input=text, text=True,
                                capture_output=True, timeout=12)
        return checked(result.returncode, result.stdout, result.stderr)

    def reset(self):
        self.sql("""TRUNCATE requests;
            UPDATE room SET clock = 0;
            UPDATE orders SET phase='new', deadline=0, intent='none', intent_identity=NULL, captured=0, refunded=0;""")


def checked(code, stdout, stderr):
    if code:
        category = 'lock/serialization (retryable)' if any(
            state in stderr for state in ('55P03', '40001', '40P01')) else 'database execution'
        raise RuntimeError(f'{category}: {stderr.strip()}')
    return stdout.strip()
