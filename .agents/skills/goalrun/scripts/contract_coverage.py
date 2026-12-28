"""Check an explicit finite contract and compare an adapter against its traces."""

import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import signal
import tempfile
import subprocess


def require(condition, message):
    if not condition:
        raise ValueError(message)


def model(contract):
    states = contract['states']
    initial = contract['initial']
    actions = contract['actions']
    edges = contract['transitions']
    require(states and actions and initial in states, 'empty domain or invalid initial state')
    require(len(set(states)) == len(states) and len(set(actions)) == len(actions),
            'duplicate states or actions')
    require(set(edges) == set(states), 'transition table must name every state')
    for state, choices in edges.items():
        require(set(choices) == set(actions), f'incomplete action domain at {state}')
        for action, edge in choices.items():
            require(edge['next'] in states and isinstance(edge['accept'], bool),
                    f'invalid transition at {state}/{action}')

    reachable = {initial}
    pending = [initial]
    while pending:
        state = pending.pop()
        for edge in edges[state].values():
            target = edge['next']
            if target not in reachable:
                reachable.add(target)
                pending.append(target)
    return reachable


def replay(contract, trace):
    state = contract['initial']
    observed = []
    for action in trace:
        edge = contract['transitions'][state][action]
        observed.append(edge)
        state = edge['next']
    return observed


def checker_paths(root, pinned):
    require(isinstance(pinned, dict), 'checker_sha256 must be an object')
    paths = {}
    for path in pinned:
        resolved = (root / path).resolve()
        require(resolved.is_relative_to(root.resolve()), f'checker path outside workspace: {path}')
        paths[path] = resolved
    return paths


def run_checker(checker, root, traces, timeout=120, *, workspace_fd=None):
    with tempfile.TemporaryDirectory() as cache:
        return _invoke_checker(checker, root, traces, timeout, workspace_fd, cache)


def _invoke_checker(checker, root, traces, timeout, workspace_fd, cache):
    env = dict(os.environ, PYTHONPYCACHEPREFIX=cache, PYTHONDONTWRITEBYTECODE="1")
    with subprocess.Popen(checker, cwd=root, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, start_new_session=True,
                          pass_fds=(workspace_fd,) if workspace_fd is not None else ()) as process:
        try:
            stdout, stderr = process.communicate(json.dumps(traces), timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            if isinstance(exc, KeyboardInterrupt):
                raise
            raise TimeoutError(f'checker exceeded {timeout} seconds') from exc
        require(process.returncode == 0, f'checker exited {process.returncode}: {stderr[-1000:]}')
        return json.loads(stdout)


def verify(root, spec, lint=False, requirements=None, *, workspace_fd=None):
    contract = spec if isinstance(spec, dict) else json.loads((root / spec).read_text())
    for field in ('version', 'source', 'assumptions', 'precondition', 'postcondition'):
        require(contract[field], f'missing {field}')
    require(contract.get('approved_by') or contract.get('decision_basis'),
            'record approval or the explicit source behind the decision')
    reachable = model(contract)
    invariant = contract['invariant']
    require(invariant['statement'] and set(reachable) <= set(invariant['allowed_states']),
            f'invariant counterexample states: {sorted(reachable - set(invariant["allowed_states"]))}')

    pinned = contract['checker_sha256']
    checker = contract['checker']
    require(checker and len(checker) >= 2 and checker[1] in pinned, 'pin the checker entrypoint')
    for path, resolved in checker_paths(root, pinned).items():
        require(hashlib.sha256(resolved.read_bytes()).hexdigest() == pinned[path],
                f'checker changed: {path}')

    depth = contract['depth']
    actions = contract['actions']
    require(type(depth) is int and 1 <= depth <= 12, 'depth must be between 1 and 12')
    count = sum(len(actions) ** n for n in range(1, depth + 1))
    require(count <= 100_000, 'finite trace domain exceeds 100000; reduce the bound')
    traces = list(itertools.chain.from_iterable(
        itertools.product(actions, repeat=n) for n in range(1, depth + 1)))

    seed = contract['seed']
    samples = contract['samples']
    require(type(seed) is int and type(samples) is int and 0 <= samples <= 10000,
            'invalid property sampling seed or count')
    rng = random.Random(seed)
    if samples:
        sample_depth = contract['sample_depth']
        require(depth < sample_depth <= 1000, 'sample depth must exceed exhaustive bound')
        traces.extend(tuple(rng.choices(actions, k=rng.randint(depth + 1, sample_depth)))
                      for _ in range(samples))

    obligations = contract['obligations']
    kinds = {'partition', 'boundary', 'combination', 'transition', 'sequence', 'failure'}
    require({item['kind'] for item in obligations} == kinds, 'coverage obligation categories missing or unknown')
    require(len({item['id'] for item in obligations}) == len(obligations), 'duplicate obligation ID')
    for item in obligations:
        require(item['req'] and (requirements is None or item['req'] in requirements),
                f'unknown requirement for obligation {item["id"]}: {item["req"]}')
    explicit = [tuple(item['trace']) for item in obligations]
    require(all(trace and all(action in actions for action in trace) for trace in explicit),
            'obligation references an empty or out-of-domain trace')
    traces = list(dict.fromkeys(traces + explicit))
    expected = [replay(contract, trace) for trace in traces]
    transitions = set()
    for trace, steps in zip(traces, expected):
        state = contract['initial']
        for action, step in zip(trace, steps):
            transitions.add((state, action))
            state = step['next']
    total = len(reachable) * len(actions)
    require(len(transitions) == total, f'missing reachable transitions: {len(transitions)}/{total}')
    if lint:
        return

    actual = run_checker(checker, root, traces, workspace_fd=workspace_fd)
    require(isinstance(actual, list) and len(actual) == len(expected), 'missing checker observations')
    for trace, want, got in zip(traces, expected, actual):
        require(json.dumps(want, sort_keys=True) == json.dumps(got, sort_keys=True), f'counterexample seed={seed} trace={trace!r} expected={want!r} actual={got!r}')
    print(f'TESTED {len(traces)} traces (seed {seed})')
    print(f'COVERED {len(obligations)}/{len(obligations)} obligations, {total}/{total} reachable transitions')
    print(f'EXHAUSTIVE {count} model-input traces through depth {depth} on the adapter')
    print(f'PROVEN finite-model invariant over {len(reachable)} reachable states: {invariant["statement"]}')
    print(f'Model assumptions: {contract["assumptions"]}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec')
    parser.add_argument('--lint', action='store_true')
    args = parser.parse_args()
    try:
        verify(Path.cwd(), args.spec, lint=args.lint)
    except (OSError, ValueError, KeyError, TypeError, TimeoutError) as exc:
        parser.exit(1, f'{exc}\n')
