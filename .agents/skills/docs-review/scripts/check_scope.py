"""Plan and validate independent review coverage. Never infer an audit verdict."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate key {key}")
        result[key] = value
    return result


def read(path):
    data = json.loads(Path(path).read_bytes(), object_pairs_hook=unique)
    require(isinstance(data, dict), f"expected an object in {path}")
    return data


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def names(values):
    require(isinstance(values, list) and all(isinstance(v, str) and v.strip() for v in values)
            and len(set(values)) == len(values), "expected distinct nonempty names")
    return set(values)


def evaluate(args):
    scope = read(args.scope)
    sources = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in names(scope['sources'])}
    rows = scope['rows']
    require(sources and isinstance(rows, dict) and rows, "empty scope")
    deps = {}
    for key, item in rows.items():
        require(key.strip() and isinstance(item, dict) and isinstance(item.get('claim'), str)
                and item['claim'].strip(), f"empty claim {key}")
        deps[key] = names(item.get('depends', []))
        require(deps[key] <= rows.keys(), f"unknown dependency of {key}")
    snapshot = digest([scope, sources])
    result = dict(snapshot=snapshot, sources=sources, rows={k: digest(v) for k, v in rows.items()})
    required, state = set(rows), 'full'
    if args.previous:
        old = read(args.previous)
        require(old.pop('seal') == digest(old), "changed review record")
        require(old['state'] in ('blocked', 'revise', 'converged'), 'expected completed review')
        if old['sources'] == sources and old['rows'].keys() == rows.keys() and not args.full:
            changed = {k for k in rows if old['rows'][k] != result['rows'][k]}
            pending = names(old['findings']) | names(old['blocked'])
            if pending - changed:
                return dict(result, state='rebuild', pending=sorted(pending - changed))
            if not changed and old['snapshot'] == snapshot:
                return dict(result, state='reuse', required=[])
            if changed:
                required, state = changed, 'delta'
                while True:
                    extra = {k for k in rows if deps[k] & required} - required
                    if not extra:
                        break
                    required |= extra
    result.update(state=state, required=sorted(required))
    if args.review:
        review = read(args.review)
        require(review['snapshot'] == snapshot, "stale review")
        checked = names(review['reviewed'])
        require(required <= checked <= rows.keys(), "missing or unknown reviewed IDs")
        findings, blocked = names(review['findings']), names(review['blocked'])
        require(findings | blocked <= checked, "unreviewed findings")
        result.update(reviewed=sorted(checked), findings=sorted(findings), blocked=sorted(blocked),
                      state='blocked' if blocked else 'revise' if findings else 'converged')
        result['seal'] = digest(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scope')
    parser.add_argument('--previous', help="last completed review record")
    parser.add_argument('--review', help="independent reviewer result")
    parser.add_argument('--full', action='store_true', help="invalidate previous scope")
    args = parser.parse_args()
    try:
        result = evaluate(args)
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps(dict(state='invalid', reason=str(error))))
        return 2
    print(json.dumps(result, sort_keys=True))
    if args.review:
        return int(result['state'] != 'converged')
    return int(result['state'] == 'rebuild')


if __name__ == '__main__':
    sys.exit(main())
