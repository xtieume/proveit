"""Convert real booking events into goalrun observations."""

import json
import sys

from booking import Booking


def observe(trace):
    booking = Booking()
    steps = []
    for event in trace:
        accepted = booking.event(event)
        steps.append({'next': booking.snapshot(), 'accept': accepted})
    return steps


if __name__ == '__main__':
    json.dump([observe(trace) for trace in json.load(sys.stdin)], sys.stdout)
