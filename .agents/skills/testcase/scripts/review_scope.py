"""Validate frozen obligation links and select the next independent review packet."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import summarize as tables


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def records(path, width):
    for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("\t")]
        if len(parts) != width or not all(parts):
            raise ValueError(f"{path}:{n}: expected {width} nonempty tab-separated fields")
        yield parts


def packet(args):
    reqs = {tables.norm(r): r for r in tables.read_requirements(args.requirements)}
    scope = {}
    for oid, req, risk in records(args.scope, 3):
        if oid in scope or tables.norm(req) not in reqs:
            raise ValueError(f"duplicate obligation or unknown requirement: {oid} {req}")
        scope[oid] = tables.norm(req)
    missing = set(reqs) - set(scope.values())
    if not scope or missing:
        raise ValueError(f"missing scope for: {sorted(reqs[r] for r in missing)}")

    text = args.cases.read_text(encoding="utf-8-sig")
    rows = tables._case_rows(text)
    if len(rows) != len(tables.parse_table(text)[1]):
        raise ValueError("duplicate IDs or ambiguous case table")
    links = {tc: [] for tc in rows}
    traces = {tc: sorted(tables.norm(r) for r in tables._split_reqs(row.get("req", "")))
              for tc, row in rows.items()}
    covered = set()
    for oid, tc in records(args.witnesses, 2):
        if oid not in scope or tc not in rows or rows[tc]["obsolete"] or scope[oid] not in traces[tc]:
            raise ValueError(f"unknown, obsolete or wrong witness: {oid} {tc}")
        if oid in links[tc]:
            raise ValueError(f"duplicate witness: {oid} {tc}")
        links[tc].append(oid)
        covered.add(oid)
    if set(scope) != covered:
        raise ValueError(f"missing witnesses: {sorted(set(scope) - covered)}")

    baseline = digest([hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in (args.source, args.requirements, args.scope)])
    cases = {tc: dict(req=traces[tc], hash=digest([row, sorted(links[tc])]))
             for tc, row in rows.items()}
    signature = digest([baseline, cases])
    previous = json.loads(args.previous.read_bytes()) if args.previous else None
    history = previous["history"] if previous is not None else []
    if signature in history:
        raise ValueError("repeated draft: diagnose the shared cause before another review")
    mode, review = "full", set(cases)
    if previous is not None and previous["baseline"] == baseline:
        old = previous["cases"]
        if set(old) - set(cases):
            raise ValueError("deleted cases: retain IDs and mark obsolete")
        mode = "delta"
        changed = {tc for tc in cases if old.get(tc) != cases[tc]}
        # Compute the transitive closure over shared requirements on BOTH revisions.
        impacted = set(changed)
        by_req = {}
        for snapshot in (old, cases):
            for tc, row in snapshot.items():
                for req in row["req"]:
                    by_req.setdefault(req, set()).add(tc)
        while changed:
            tc = changed.pop()
            for row in (old.get(tc, {}), cases[tc]):
                for req in row.get("req", []):
                    more = by_req.pop(req, set()) - impacted
                    changed.update(more)
                    impacted.update(more)
        review = impacted
    return dict(baseline=baseline, cases=cases, history=history + [signature],
                obligations=len(scope), mode=mode, review=sorted(review))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("--out", type=Path)
    output.add_argument("--check", type=Path)
    for key in ("source", "requirements", "scope", "cases", "witnesses", "previous"):
        parser.add_argument("--" + key, type=Path, required=key != "previous")
    args = parser.parse_args()
    try:
        result = packet(args)
        if args.check:
            reviewed = json.loads(args.check.read_bytes())
            if reviewed != result:
                raise ValueError("stale or altered review packet")
        else:
            with args.out.open("x", encoding="utf8") as out:
                json.dump(result, out, indent=2)
        print(f"{result['mode']}: {len(result['review'])}/{len(result['cases'])} cases to review; "
              f"{result['obligations']} obligations linked")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        sys.exit(f"review blocked: {exc}")


if __name__ == "__main__":
    main()
