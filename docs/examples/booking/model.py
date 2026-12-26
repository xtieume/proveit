"""Finite reference rules for spec.md, with no implementation dependency."""

from collections import deque
import json


def key(state):
    return json.dumps(state, separators=(',', ':'))


ACTIONS = ['tick'] + [
    f'{guest}:{action}' for guest in range(2)
    for action in ('hold', 'pay', 'retry', 'capture', 'cancel', 'refund')
]
INITIAL = (('new', 0, 'none', 0, 0),) * 2


def advance(state, event):
    if event == 'tick':
        return tuple(
            ('closed' if remaining == 1 else phase, max(remaining - 1, 0), payment, debit, credit)
            for phase, remaining, payment, debit, credit in state
        ), True
    guest, action = event.split(':')
    index = int(guest)
    phase, remaining, payment, debit, credit = state[index]
    # Each rule maps an event's spec guard to its observable post-state.
    room_free = all(order[0] not in {'held', 'booked'} for order in state)
    rules = {
        'hold': (phase == 'new' and room_free, ('held', 2, 'none', 0, 0)),
        'pay': (phase == 'held' and payment == 'none', (phase, remaining, 'pending', 0, 0)),
        'retry': (payment == 'pending', state[index]),
        'capture': (payment == 'pending',
                    ('booked', 0, 'paid', 100, 0) if phase == 'held'
                    else ('closed', 0, 'refund_due', 100, 0)),
        'cancel': (phase in {'held', 'booked'},
                   ('closed', 0, 'refund_due' if payment == 'paid' else payment, debit, credit)),
        'refund': (payment == 'refund_due', (phase, 0, 'refunded', debit, 100)),
    }
    allowed, updated = rules[action]
    return (state[:index] + (updated,) + state[index + 1:] if allowed else state), allowed


def invariant(state):
    return (sum(order[0] in {'held', 'booked'} for order in state) <= 1
            and all(0 <= credit <= debit <= 100 for _, _, _, debit, credit in state))


def domain():
    todo = deque([(INITIAL, ())])
    witnesses = {INITIAL: ()}
    transitions = {}
    allowed = []
    while todo:
        state, trace = todo.popleft()
        if invariant(state):
            allowed.append(key(state))
        edges = {}
        for action in ACTIONS:
            target, accepted = advance(state, action)
            edges[action] = {'next': key(target), 'accept': accepted}
            if target not in witnesses:
                witnesses[target] = trace + (action,)
                todo.append((target, witnesses[target]))
        transitions[key(state)] = edges
    return transitions, allowed, witnesses
