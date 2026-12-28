"""Example booking implementation. The test model never imports this module."""

import json
from dataclasses import dataclass


@dataclass
class Order:
    status: str = 'new'
    deadline: int = 0
    intent: str = 'none'
    captured: int = 0
    refunded: int = 0


class Booking:
    def __init__(self):
        self.clock = 0
        self.orders = [Order(), Order()]
        self.retry_count = [0, 0]

    def event(self, event):
        if event == 'tick':
            self.clock += 1
            for order in self.orders:
                if order.status == 'held' and self.clock == order.deadline:
                    order.status = 'closed'
            return True

        customer, action = event.split(':')
        index = int(customer)
        order = self.orders[index]
        if action == 'hold' and order.status == 'new':
            if any(other.status in ('held', 'booked') for other in self.orders):
                return False
            order.status = 'held'
            order.deadline = self.clock + 2
        elif action == 'pay' and order.status == 'held' and order.intent == 'none':
            order.intent = 'pending'
        elif action == 'retry' and order.intent == 'pending':
            self.retry_count[index] += 1
        elif action == 'capture' and order.intent == 'pending':
            order.captured += 100
            if order.status == 'held':
                order.status = 'booked'
                order.intent = 'paid'
            else:
                order.intent = 'refund_due'
        elif action == 'cancel' and order.status in ('held', 'booked'):
            order.status = 'closed'
            if order.intent == 'paid':
                order.intent = 'refund_due'
        elif action == 'refund' and order.intent == 'refund_due':
            order.intent = 'refunded'
            order.refunded += 100
        else:
            return False
        return True

    def snapshot(self):
        return json.dumps([
            [order.status, order.deadline - self.clock if order.status == 'held' else 0,
             order.intent, order.captured, order.refunded]
            for order in self.orders
        ], separators=(',', ':'))
