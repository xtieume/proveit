"""Loopback-only demo HTTP API backed by the PostgreSQL booking functions."""

from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re

from database import HERE, postgres

ACTIONS = {'hold', 'extend', 'pay', 'retry', 'capture', 'cancel', 'refund', 'tick'}


def snapshot(db):
    return json.loads(db.sql("""SELECT json_build_object(
        'clock', (SELECT clock FROM room),
        'orders', (SELECT json_agg(row_to_json(o) ORDER BY guest) FROM orders o),
        'available', NOT EXISTS (SELECT FROM orders WHERE phase IN ('held','booked'))
    );"""))


def run_server(db):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def output(self, body, status=200, content_type='application/json'):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except BrokenPipeError:
                pass

        def reply(self, payload, status=200):
            self.output(json.dumps(payload).encode(), status)

        def do_GET(self):
            if self.path.split('?')[0] == '/':
                self.output((HERE / 'index.html').read_bytes(), content_type='text/html; charset=utf-8')
            elif self.path == '/api/booking':
                self.reply(snapshot(db))
            else:
                self.reply({'error': 'Page not found.'}, 404)

        def do_POST(self):
            if self.path != '/api/event':
                self.reply({'error': 'Page not found.'}, 404)
                return
            try:
                size = int(self.headers.get('Content-Length', 0))
                if not 0 < size <= 4096:
                    raise ValueError('Invalid request size.')
                payload = json.loads(self.rfile.read(size))
                guest, action, key = (payload[field] for field in ('guest', 'action', 'id'))
                if type(guest) is not int or guest not in (0, 1) or action not in ACTIONS:
                    raise ValueError('Invalid guest or action.')
                if not isinstance(key, str) or not re.fullmatch(r'[a-zA-Z0-9-]{1,64}', key):
                    raise ValueError('Invalid request ID.')
                if action == 'hold':
                    check_in = date.fromisoformat(payload['date'])
                    if not date(2027, 1, 1) <= check_in <= date(2027, 1, 31):
                        raise ValueError('Choose a January 2027 arrival.')
                    people = payload['people']
                    if type(people) is not int or not 1 <= people <= 2:
                        raise ValueError('Choose one or two guests.')
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                self.reply({'error': str(exc)}, 400)
                return
            try:
                accepted = db.sql(f"SELECT booking_event({guest}, '{action}', '{key}');") == 't'
                self.reply({'accepted': accepted, 'booking': snapshot(db)}, 200 if accepted else 409)
            except RuntimeError as exc:
                if '22023' in str(exc):
                    self.reply({'error': 'Request ID conflicts with an earlier operation.'}, 409)
                else:
                    self.reply({'error': 'Database unavailable. Retry this request.'}, 503)

    return ThreadingHTTPServer(('127.0.0.1', 0), Handler)


if __name__ == '__main__':
    with postgres() as database, run_server(database) as server:
        print(f'http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
