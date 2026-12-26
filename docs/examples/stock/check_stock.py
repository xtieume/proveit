"""Example adapter for a stock implementation separate from the model table."""

import json
import sys


def observe(trace):
    held = 0
    observations = []
    for operation in trace:
        change = int(operation)
        candidate = held + change
        accept = 0 <= candidate <= 2
        if accept:
            held = candidate
        observations.append({'next': str(held), 'accept': accept})
    return observations


if __name__ == '__main__':
    json.dump([observe(trace) for trace in json.load(sys.stdin)], sys.stdout)
