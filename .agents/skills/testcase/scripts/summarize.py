#!/usr/bin/env python3
"""Count and lint a markdown test case table, and optionally export it as CSV.

Counting rows by hand is the step a model gets wrong, so it is done here instead.
So is deciding whether the table is actually risk-covering or just happy-path heavy.

    python3 summarize.py "$TESTCASES"
    python3 summarize.py "$TESTCASES" --requirements "$GOAL_DIR/reqs.txt"
    python3 summarize.py "$TESTCASES" --csv "$TESTCASE_DIR/out.csv"
    python3 summarize.py --diff "$TESTCASE_DIR/previous.md" "$TESTCASES"
    python3 summarize.py "$TESTCASES" --rounds "$TESTCASE_DIR/rounds.md"   # exit 3 = paused
    python3 summarize.py --selfcheck
"""

import argparse
import csv
import os
import re
import sys
import tempfile
from collections import Counter

CATEGORIES = [
    "Positive", "Negative", "Boundary", "Validation", "State", "Permission",
    "Error", "Data", "UI", "Integration", "Regression",
]
PRIORITIES = ["P0", "P1", "P2"]
AUTOMATABLE = ["Y", "N"]

# Categories that verify something other than the feature working. A requirement
# covered only by cases outside this set was tested for success alone.
RISK_CATEGORIES = {"Negative", "Boundary", "Validation", "Error", "Permission"}

# Share of Positive cases above which the table is treated as happy-path heavy.
POSITIVE_SHARE_LIMIT = 0.40
# Under this many cases the ratio says nothing, so it is not checked.
RATIO_MIN_ROWS = 10

OBSOLETE = "[OBSOLETE]"

# Phrases that mean the step has no concrete test data.
VAGUE = [
    "valid value", "invalid value", "some value", "any value", "appropriate value",
    "適切な値", "正しい値", "有効な値", "任意の値",
]

# An accepted coverage gap, with the reason on the record:
#   <!-- coverage-ok: R7 — label is display-only, there is no invalid input -->
SUPPRESS_RE = re.compile(r"<!--\s*coverage-ok:(?P<body>.*?)-->", re.DOTALL)
SUPPRESS_SPLIT = re.compile(r"\s+(?:—|–|-{1,2})\s+")

# Second-pass round log: one row per review round.
ROUND_LOG_COLUMNS = ["round", "status", "affected", "decision"]
ROUND_STATUSES = {"merged", "converged", "rebuilt", "escalated", "incomplete"}
PAUSES = {"escalated", "incomplete"}
NEEDS_DECISION = {"rebuilt", "escalated", "incomplete"}
# Rounds in a row that kept changing cases before the loop must go back to the source.
MATERIAL_ROUND_LIMIT = 5
TBD_MARK = "TBD — requirement clarification needed"
PAUSED_EXIT = 3


def _cells(line):
    # ponytail: naive split on "|". A literal pipe inside a cell must be written
    # as &#124;. Full markdown escaping would need a real parser.
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _blocks(text):
    """Yield each run of consecutive lines starting with '|'."""
    block = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("|"):
            block.append(line)
        elif block:
            yield block
            block = []
    if block:
        yield block


def _is_separator(line):
    return set(line.replace("|", "").replace(" ", "")) <= set("-:")


def _realign(row, headers, canonical):
    """Re-order one row's cells onto the canonical column order, by header name.

    A file written over several sessions ends up with tables that carry the same
    columns in a different order, or drop an optional one. Reading them all with
    the first table's indices would silently report the wrong column.
    """
    by_name = {h.lower(): c for h, c in zip(headers, row)}
    return [by_name.get(h.lower(), "") for h in canonical]


def parse_table(text):
    """Return (headers, rows) for EVERY test case table in the file, merged.

    A file grows one section per feature, each with its own table, and every one of
    them is live test cases. Reading only the first meant duplicate IDs across
    sections went unreported and whole sections were never linted — silently, since
    the count still looked plausible. Tables are merged onto the first Priority
    table's column order.

    Falls back to the biggest table when no header has a Priority column, so a
    mis-typed header still gets counted rather than skipped.
    """
    canonical = None
    merged = []
    best = None
    for block in _blocks(text):
        if len(block) < 3 or not _is_separator(block[1]):
            continue
        headers = _cells(block[0])
        rows = [_cells(l) for l in block[2:]]
        if "priority" in [h.lower() for h in headers]:
            if canonical is None:
                canonical = headers
                merged.extend(rows)
            else:
                merged.extend(_realign(r, headers, canonical) for r in rows)
        elif best is None or len(rows) > len(best[1]):
            best = (headers, rows)
    if canonical is not None:
        return canonical, merged
    return best if best else (None, [])


def col(headers, *names):
    low = [h.lower() for h in headers]
    for n in names:
        if n in low:
            return low.index(n)
    return None


def get(row, idx):
    return row[idx] if idx is not None and idx < len(row) else ""


def is_obsolete(headers, row):
    """The marker counts only in the ID or Test Case cell. Anywhere else it is
    content — an expected result may legitimately quote the word."""
    for idx in (col(headers, "id"), col(headers, "test case")):
        if OBSOLETE in get(row, idx):
            return True
    return False


def live_rows(headers, rows):
    """Rows still in force. Obsolete cases stay in the file but are not counted."""
    return [r for r in rows if not is_obsolete(headers, r)]


def norm(key):
    """Comparison form for Req values, requirement-list IDs and coverage-ok keys."""
    return key.strip().casefold()


def _split_reqs(cell):
    """Split a Req cell (`R1, R2`) the same way goalrun's report.py splits it."""
    return [p.strip() for p in re.split(r"[,;/+]", cell) if p.strip()]


def suppressions(text):
    """Return ({key: reason}, problems) for the coverage-ok comments in the file.

    `goalrun` has a sibling marker, `no-row-ok:`, for a requirement with no ledger row.
    Deliberately a different word: this one never excuses a requirement with no case.
    """
    found, problems = {}, []
    for m in SUPPRESS_RE.finditer(text):
        parts = SUPPRESS_SPLIT.split(m.group("body").strip(), maxsplit=1)
        key = re.sub(r"[\s—–-]+$", "", parts[0].strip())
        reason = parts[1].strip() if len(parts) > 1 else ""
        if not key:
            problems.append("coverage-ok comment with no key")
        elif not reason:
            problems.append(f"coverage-ok: {key} — no reason given, state why the gap is accepted")
        else:
            found[key] = reason
    return found, problems


def lint(headers, rows):
    """Return a list of human-readable problems."""
    problems = []
    i_id = col(headers, "id")
    i_cat = col(headers, "category")
    i_pri = col(headers, "priority")
    i_exp = col(headers, "expected result", "expected")
    i_steps = col(headers, "steps")
    i_req = col(headers, "req", "requirement")
    i_auto = col(headers, "automatable")
    i_evidence = col(headers, "evidence")

    for name, idx in [("ID", i_id), ("Category", i_cat), ("Priority", i_pri),
                      ("Expected Result", i_exp), ("Steps", i_steps), ("Req", i_req), ("Evidence", i_evidence)]:
        if idx is None:
            problems.append(f"missing column: {name}")

    seen = Counter(get(r, i_id) for r in rows if get(r, i_id))
    for tc_id, n in seen.items():
        if n > 1:
            problems.append(f"duplicate ID: {tc_id} appears {n} times")

    for n, row in enumerate(rows, 1):
        tc_id = get(row, i_id) or f"row {n}"
        if not get(row, i_id):
            problems.append(f"row {n}: empty ID")
        if is_obsolete(headers, row):
            continue
        if i_evidence is not None and not get(row, i_evidence):
            problems.append(f"{tc_id}: empty Evidence (use — for none)")
        if not get(row, i_exp):
            problems.append(f"{tc_id}: empty Expected Result")
        if not get(row, i_req):
            problems.append(f"{tc_id}: no Req traceability (use REG for regression)")
        pri = get(row, i_pri)
        if pri and pri not in PRIORITIES:
            problems.append(f"{tc_id}: invalid Priority {pri!r} (use P0/P1/P2)")
        cat = get(row, i_cat)
        if cat and cat not in CATEGORIES:
            problems.append(f"{tc_id}: unknown Category {cat!r}")
        auto = get(row, i_auto)
        if i_auto is not None and auto and auto not in AUTOMATABLE:
            problems.append(f"{tc_id}: invalid Automatable {auto!r} (use Y/N)")
        steps = get(row, i_steps).lower()
        for phrase in VAGUE:
            if phrase in steps:
                problems.append(f"{tc_id}: vague step — {phrase!r}, use concrete data")
                break

    return problems


def coverage(headers, rows, suppressed):
    """Return (problems, notes) for happy-path bias and per-requirement risk cover.

    Rule 1 of the skill — never generate only happy paths — is checked here rather
    than left to the model's own judgement about its own output.
    """
    problems, notes = [], []
    i_cat = col(headers, "category")
    i_req = col(headers, "req", "requirement")
    live = live_rows(headers, rows)

    sup = {norm(k): (k, v) for k, v in suppressed.items()}

    if len(live) >= RATIO_MIN_ROWS:
        pos = sum(1 for r in live if get(r, i_cat) == "Positive")
        share = pos / len(live)
        over = share > POSITIVE_SHARE_LIMIT
        if over and "positive-ratio" not in sup:
            problems.append(
                f"happy-path heavy: {pos}/{len(live)} live cases are Positive "
                f"({share:.0%} > {POSITIVE_SHARE_LIMIT:.0%}) — add risk cases, or accept it with "
                "<!-- coverage-ok: positive-ratio — reason -->")
        elif over:
            notes.append(f"Positive share {share:.0%} accepted: {sup['positive-ratio'][1]}")
        else:
            notes.append(f"Positive share: {share:.0%} of {len(live)} live cases")

    by_req = {}
    for row in live:
        cat = get(row, i_cat)
        for req in _split_reqs(get(row, i_req)):
            if norm(req) != "reg":
                by_req.setdefault(norm(req), (req, set()))[1].add(cat)

    for key, (req, cats) in by_req.items():
        if cats & RISK_CATEGORIES:
            continue
        if key in sup:
            notes.append(f"{req} success-path only, accepted: {sup[key][1]}")
            continue
        have = "/".join(sorted(c for c in cats if c)) or "uncategorized"
        problems.append(
            f"{req}: success-path cases only ({have}) — add a "
            f"Negative/Boundary/Validation/Error/Permission case, or accept it with "
            f"<!-- coverage-ok: {req} — reason -->")

    for key, (orig, _) in sup.items():
        if key == "positive-ratio":
            continue
        if key not in by_req:
            problems.append(f"stale coverage-ok: {orig} has no live case, remove the comment")
        elif by_req[key][1] & RISK_CATEGORIES:
            problems.append(f"stale coverage-ok: {orig} now has risk cases, remove the comment")

    return problems, notes


def read_requirements(path):
    """Requirement IDs, one per line. '#' comments and 'ID: description' both fine.
    Duplicates keep their first occurrence."""
    ids, seen = [], set()
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                rid = re.split(r"[:\s]", line, maxsplit=1)[0]
                if norm(rid) not in seen:
                    seen.add(norm(rid))
                    ids.append(rid)
    return ids


def requirement_coverage(headers, rows, req_ids):
    """Return (problems, report) mapping the requirement list onto the table.

    The table only proves case -> requirement. This is the other direction: a
    requirement nothing traces to is the gap a second pass over the table cannot see.
    """
    i_req = col(headers, "req", "requirement")
    # one case may trace to several requirements (`R1, R2`), split as goalrun's report splits them
    cells = [_split_reqs(get(r, i_req)) for r in live_rows(headers, rows)]
    counts = Counter(norm(p) for parts in cells for p in parts)
    listed = {norm(r) for r in req_ids}

    problems, out = [], ["## Requirement Coverage", ""]
    for rid in req_ids:
        n = counts.get(norm(rid), 0)
        out.append(f"{rid}: {n} case(s)" if n else f"{rid}: 0  <- no test case traces here")
        if not n:
            problems.append(f"requirement {rid}: no test case traces to it")

    originals = {norm(p): p for parts in cells for p in parts}
    for key in sorted(k for k in counts if k and k != "reg" and k not in listed):
        problems.append(f"Req {originals[key]!r} is not in the requirement list — typo, or the list is stale")

    return problems, "\n".join(out)


def diff_tables(old_text, new_text):
    """Return (report, problems) comparing two test case tables by ID."""
    o_head, o_rows = parse_table(old_text)
    n_head, n_rows = parse_table(new_text)
    if not o_head or not n_head:
        return "", ["--diff needs a markdown test case table in both files"]

    def index(headers, rows):
        # the marker is allowed in the ID cell, so strip it before matching — otherwise
        # marking a case obsolete there reads as the ID being deleted outright
        i = col(headers, "id")
        out, clashes = {}, []
        for r in rows:
            key = get(r, i).replace(OBSOLETE, "").strip()
            # a raw duplicate id is lint's finding elsewhere; a collision created by stripping
            # the marker — a live case and its [OBSOLETE] namesake — the diff cannot read
            if key in out and (OBSOLETE in get(r, i)) != (OBSOLETE in get(out[key], i)):
                clashes.append(f"--diff: {key} appears both live and [OBSOLETE] — the diff "
                               f"cannot tell which row changed")
            out[key] = r
        return out, clashes

    (old, o_clash), (new, n_clash) = index(o_head, o_rows), index(n_head, n_rows)
    if o_clash or n_clash:
        # same shape as an unreadable table above: no report, and the reason on the problem
        # channel this function already returns, not a process kill from inside a helper
        return "", o_clash + n_clash
    added = [k for k in new if k not in old]
    removed = [k for k in old if k not in new]

    new_cols = [h for h in n_head if col(o_head, h.lower()) is None]
    obsoleted, changed = [], []
    for tc_id in (k for k in new if k in old):
        fields = [h for h in n_head
                  if col(o_head, h.lower()) is not None
                  and get(old[tc_id], col(o_head, h.lower())) != get(new[tc_id], col(n_head, h.lower()))]
        if not fields:
            continue
        if is_obsolete(n_head, new[tc_id]) and not is_obsolete(o_head, old[tc_id]):
            obsoleted.append(tc_id)
        else:
            changed.append((tc_id, fields))

    out = ["## Diff", "",
           f"added: {len(added)}   changed: {len(changed)}   "
           f"marked obsolete: {len(obsoleted)}   deleted: {len(removed)}", ""]
    for h in new_cols:
        out.append(f"new column: {h} (not compared)")
    for tc_id in added:
        out.append(f"+ {tc_id}")
    for tc_id in obsoleted:
        out.append(f"~ {tc_id} [OBSOLETE]")
    for tc_id, fields in changed:
        out.append(f"* {tc_id}: {', '.join(fields)}")
    for tc_id in removed:
        out.append(f"- {tc_id}")

    problems = [f"{tc_id} was deleted — IDs are permanent, mark it {OBSOLETE} instead"
                for tc_id in removed]
    return "\n".join(out), problems


def _reviewed_index(headers, rows):
    """{case ID: {column: cell}} for comparing a table with its reviewed copy."""
    names = [{"expected": "expected result", "requirement": "req"}.get(h.lower(), h.lower())
             for h in headers]
    i_id = col(headers, "id")
    return {get(r, i_id).replace(OBSOLETE, "").strip(): dict(zip(names, r)) | {"obsolete": is_obsolete(headers, r)}
            for r in rows if get(r, i_id).strip()}


def changed_since_review(reviewed, live):
    """IDs whose case differs from the reviewed copy, beyond its title or a Y to N flip."""
    old, new = _reviewed_index(*reviewed), _reviewed_index(*live)
    out = []
    for tc in sorted(set(old) | set(new)):
        a, b = old.get(tc), new.get(tc)
        if a is None or b is None:
            out.append(tc)
            continue
        moved = {c for c in set(a) | set(b) if a.get(c, "") != b.get(c, "")} - {"test case"}
        if (a.get("automatable", "").strip(), b.get("automatable", "").strip()) == ("Y", "N"):
            moved.discard("automatable")
        if moved:
            out.append(tc)
    return out


def check_rounds(headers, rows, log_path):
    """Return (report, problems, paused) for the second-pass round log.

    The loop has no fixed cap and ends one of three ways: converged (the round changed
    nothing), escalated (a question for the requirement owner) or incomplete (made to
    stop). A requirement that keeps changing is sent back to its source: the round after
    two running that touched it is rebuilt from the requirement text or escalated.
    """
    try:
        with open(log_path, encoding="utf-8-sig") as f:
            log_text = f.read()
    except (OSError, UnicodeDecodeError) as e:
        return "", [f"--rounds: cannot read {log_path}: {getattr(e, 'strerror', None) or e}"], False
    tables = [b for b in _blocks(log_text) if len(b) >= 3 and _is_separator(b[1])
              and "round" in [h.lower() for h in _cells(b[0])]]
    if len(tables) != 1 or [h.lower() for h in _cells(tables[0][0])] != ROUND_LOG_COLUMNS:
        return "", [f"--rounds: {log_path} needs exactly one table with columns "
                    f"Round | Status | Affected | Decision"], False

    i_id, i_req = col(headers, "id"), col(headers, "req", "requirement")
    i_exp = col(headers, "expected result", "expected")
    req_of = {get(r, i_id).replace(OBSOLETE, "").strip(): _split_reqs(get(r, i_req)) for r in rows}
    problems, log = [], []
    for n, line in enumerate(tables[0][2:], 1):
        cells = _cells(line)
        r = dict(zip(ROUND_LOG_COLUMNS, cells))
        status = r.get("status", "").strip().lower()
        if len(cells) != len(ROUND_LOG_COLUMNS):
            problems.append(f"round log row {n}: {len(cells)} cells for 4 columns")
        if r.get("round", "").strip() != str(n):
            problems.append(f"round log row {n}: Round is '{r.get('round', '')}' — number rounds 1, 2, 3 …")
        if status not in ROUND_STATUSES:
            problems.append(f"round {n}: unknown Status '{r.get('status', '')}' "
                            f"(use {', '.join(sorted(ROUND_STATUSES))})")
        affected = [a for a in _split_reqs(r.get("affected", "")) if a not in ("—", "-")]
        reqs = {q for a in affected for q in (req_of.get(a) or [a])}
        log.append((n, status, affected, reqs, r.get("decision", "").strip()))
    if not log:
        problems.append(f"--rounds: {log_path} logs no round")
    if problems:
        return "", problems, False

    streak = 0
    for k, (n, status, affected, reqs, decision) in enumerate(log):
        prev = log[k - 1] if k else None
        if prev and prev[1] == "converged":
            problems.append(f"round {n} follows a converged round — that loop is finished; a "
                            f"re-run against an updated requirement starts a new log")
        if prev and prev[1] == "escalated" and not decision:
            problems.append(f"round {n} resumes after escalated — record the owner's answer in "
                            f"its Decision")
        if status in NEEDS_DECISION and not decision:
            what = {"rebuilt": "the requirement text that settles it",
                    "escalated": "the question for the owner",
                    "incomplete": "the findings left unmerged"}[status]
            problems.append(f"round {n}: {status} needs a Decision — {what}")
        if status == "converged" and affected:
            problems.append(f"round {n}: converged but lists affected {', '.join(affected)} — a "
                            f"converged round changes nothing")
        if status == "merged" and not affected:
            problems.append(f"round {n}: merged but lists nothing affected — log it converged")
        if status == "merged" and k >= 2:
            a, b = log[k - 2], log[k - 1]
            again = sorted(a[3] & b[3]) if a[1] == b[1] == "merged" else []
            if again:
                problems.append(f"round {n}: {', '.join(again)} changed in rounds {a[0]} and {b[0]} "
                                f"— go back to the source: log this round rebuilt with the "
                                f"requirement text that settles it, or escalated with the question")
        if status == "merged" and streak >= MATERIAL_ROUND_LIMIT:
            problems.append(f"round {n} ran after {MATERIAL_ROUND_LIMIT} rounds that kept changing "
                            f"cases — log it rebuilt or escalated before another round")
        if status == "merged":
            streak += 1
        elif status in ("rebuilt", "escalated"):
            streak = 0  # going back to the source or the owner clears it; being stopped does not

    decisions = " ".join(d for *_, d in log)
    for r in rows:
        tc = get(r, i_id).replace(OBSOLETE, "").strip()
        named = re.search(rf"(?<![\w-]){re.escape(tc)}(?![\w-])", decisions)
        if not is_obsolete(headers, r) and get(r, i_exp).startswith(TBD_MARK) and not named:
            problems.append(f"{tc}: frozen as TBD but no round's Decision names it — record the "
                            f"question for the owner")

    n, last, _, _, decision = log[-1]
    paused = last in PAUSES
    if last in ("merged", "rebuilt"):
        problems.append(f"round log ends on {last} — run another round")
    if last == "converged":
        reviewed = os.path.join(os.path.dirname(os.path.abspath(log_path)), "reviewed.md")
        try:
            with open(reviewed, encoding="utf-8-sig") as f:
                moved = changed_since_review(parse_table(f.read()), (headers, rows))
        except (OSError, UnicodeDecodeError):
            problems.append(f"no reviewed copy at {reviewed} — copy the table there when the "
                            f"loop converges")
        else:
            if moved:
                problems.append(f"changed since review: {', '.join(moved)} — run a review round "
                                f"on them")
    head = (f"PAUSED at round {n} ({last}): {decision}" if paused
            else f"converged at round {n}" if last == "converged" else f"unfinished at round {n}")
    return f"## Review loop\n\n{head}", problems, paused


def summary(headers, rows):
    i_cat = col(headers, "category")
    i_pri = col(headers, "priority")
    i_auto = col(headers, "automatable")
    live = live_rows(headers, rows)
    cats = Counter(get(r, i_cat) for r in live)
    pris = Counter(get(r, i_pri) for r in live)

    out = ["## Coverage Summary", "", f"Total test cases: {len(live)}"]
    obsolete = len(rows) - len(live)
    if obsolete:
        out.append(f"Obsolete, not counted: {obsolete}")
    out.append("")
    for p in PRIORITIES:
        out.append(f"{p}: {pris.get(p, 0)}")
    out.append("")
    for c in CATEGORIES:
        n = cats.get(c, 0)
        out.append(f"{c}: {n}" if n else f"{c}: 0  <- none, confirm N/A or add cases")
    extra = set(cats) - set(CATEGORIES) - {""}
    for c in sorted(extra):
        out.append(f"{c} (unrecognized): {cats[c]}")
    if i_auto is not None:
        autos = Counter(get(r, i_auto) for r in live)
        out += ["", f"Automatable Y: {autos.get('Y', 0)}   N: {autos.get('N', 0)}"]
    return "\n".join(out)


def to_csv(headers, rows, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


SAMPLE = """
Intro text.

| ID | Req | Category | Test Case | Preconditions | Steps | Expected Result | Priority | Automatable | Evidence |
| -- | --- | -------- | --------- | ------------- | ----- | --------------- | -------- | ----------- | --- |
| TC-A-001 | R1 | Positive | happy | none | enter `100` | saved | P0 | Y | — |
| TC-A-001 | R1 | Boundary | dup id | none | enter `0` | saved | P1 | N | — |
| TC-A-003 | | Nonsense | no req | none | enter a valid value | | P5 | maybe | — |
| TC-A-004 | R2 | Positive | gone | none | enter `1` | saved | P2 | Y | — |
"""

# 11 live cases, 9 of them Positive. R3 is covered by Positive only, R4 by Boundary.
RATIO_SAMPLE = """
| ID | Req | Category | Steps | Expected Result | Priority | Evidence |
| -- | --- | -------- | ----- | --------------- | -------- | --- |
""" + "".join(
    f"| TC-B-{n:03d} | R3 | Positive | enter `{n}` | saved | P1 | — |\n" for n in range(1, 9)
) + """| TC-B-009 | R4 | Boundary | enter `0` | rejected | P0 | — |
| TC-B-010 | R4 | Positive | enter `1` | saved | P1 | — |
| TC-B-011 | REG | Regression | reopen | unchanged | P2 | — |
| TC-B-012 [OBSOLETE] | R5 | Positive | old | saved | P2 | — |
"""


def selfcheck():
    headers, rows = parse_table(SAMPLE)
    assert headers[0] == "ID", headers
    assert len(rows) == 4, rows

    problems = "\n".join(lint(headers, rows))
    for expected in ["duplicate ID: TC-A-001", "TC-A-003: empty Expected Result",
                     "TC-A-003: no Req traceability", "invalid Priority 'P5'",
                     "unknown Category 'Nonsense'", "vague step",
                     "TC-A-003: invalid Automatable 'maybe'"]:
        assert expected in problems, f"missing {expected!r} in:\n{problems}"
    assert "missing column" not in problems, problems
    assert "\n".join(lint(["Test Case"], [["x"]])).count("missing column") == 7

    assert "missing column: Evidence" in lint(["ID"], [["TC-1"]])
    assert "TC-1: empty Evidence (use — for none)" in lint(["ID", "Evidence"], [["TC-1", ""]])
    assert not any("Evidence" in p for p in lint(["ID", "Evidence"], [["TC-1", "—"]]))

    text = summary(headers, rows)
    assert "Total test cases: 4" in text
    assert "P0: 1" in text and "P1: 1" in text and "P2: 1" in text
    assert "Permission: 0  <- none" in text
    assert "Nonsense (unrecognized): 1" in text
    assert "Automatable Y: 2   N: 1" in text
    assert "Obsolete" not in text

    # Ratio and per-requirement risk cover.
    r_head, r_rows = parse_table(RATIO_SAMPLE)
    assert len(live_rows(r_head, r_rows)) == 11, r_rows
    assert "Obsolete, not counted: 1" in summary(r_head, r_rows)
    cov, notes = coverage(r_head, r_rows, {})
    joined = "\n".join(cov)
    assert "happy-path heavy: 9/11" in joined, joined
    assert "R3: success-path cases only (Positive)" in joined, joined
    assert "R4" not in joined and "REG" not in joined, joined

    cov, notes = coverage(r_head, r_rows, {"positive-ratio": "read-only screen", "R3": "no invalid input"})
    assert cov == [], cov
    assert any("Positive share 82% accepted" in n for n in notes), notes
    assert any("R3 success-path only, accepted" in n for n in notes), notes

    cov, _ = coverage(r_head, r_rows, {"R4": "why", "R9": "why"})
    joined = "\n".join(cov)
    assert "stale coverage-ok: R4 now has risk cases" in joined, joined
    assert "stale coverage-ok: R9 has no live case" in joined, joined

    # Under RATIO_MIN_ROWS the ratio is not checked at all.
    cov, notes = coverage(headers, rows, {})
    assert not any("happy-path heavy" in p for p in cov), cov
    assert not any("Positive share" in n for n in notes), notes

    found, sup_problems = suppressions(
        "<!-- coverage-ok: R7 — display only -->\n"
        "<!-- coverage-ok: R8 -->\n"
        "<!-- coverage-ok: R9 —  -->\n"
        "<!-- coverage-ok:  -->\n")
    assert found == {"R7": "display only"}, found
    assert "coverage-ok: R8 — no reason given" in "\n".join(sup_problems), sup_problems
    assert "coverage-ok: R9 — no reason given" in "\n".join(sup_problems), sup_problems
    assert "coverage-ok comment with no key" in "\n".join(sup_problems), sup_problems

    # Case-insensitive matching: table R3 vs suppression r3, requirement list r4.
    cov, notes = coverage(r_head, r_rows, {"positive-ratio": "why", "r3": "no invalid input"})
    assert cov == [], cov
    assert any("R3 success-path only, accepted" in n for n in notes), notes
    req_problems, _ = requirement_coverage(r_head, r_rows, ["r3", "r4"])
    assert req_problems == [], req_problems

    # The marker only counts in the ID / Test Case cell, not in content.
    quoted = SAMPLE.replace("| saved | P2 | Y |", "| error says [OBSOLETE] per spec | P2 | Y |")
    q_head, q_rows = parse_table(quoted)
    assert len(live_rows(q_head, q_rows)) == len(q_rows), "content mention treated as obsolete"

    # Two-way traceability.
    req_problems, report = requirement_coverage(r_head, r_rows, ["R3", "R4", "R6"])
    assert "R6: 0  <- no test case traces here" in report, report
    joined = "\n".join(req_problems)
    assert "requirement R6: no test case traces to it" in joined, joined
    assert "Req 'R5' is not in the requirement list" not in joined, joined  # obsolete row
    shared = [["TC-X", "R3, R6", "P1"]]
    req_problems, _ = requirement_coverage(["ID", "Req", "Priority"], shared, ["R3", "R6"])
    assert req_problems == [], req_problems
    req_problems, _ = requirement_coverage(r_head, r_rows, ["R3"])
    assert "Req 'R4' is not in the requirement list" in "\n".join(req_problems), req_problems

    # Diff by ID.
    older = SAMPLE.replace("| TC-A-004 | R2 | Positive | gone | none | enter `1` | saved | P2 | Y | — |\n", "")
    report, diff_problems = diff_tables(SAMPLE, older)
    assert "+ " not in report and "- TC-A-004" in report, report
    assert "TC-A-004 was deleted" in "\n".join(diff_problems), diff_problems
    report, diff_problems = diff_tables(older, SAMPLE)
    assert "+ TC-A-004" in report and diff_problems == [], report
    marked = SAMPLE.replace("| TC-A-004 | R2 | Positive | gone |", "| TC-A-004 | R2 | Positive | gone [OBSOLETE] |")
    report, diff_problems = diff_tables(SAMPLE, marked)
    assert "~ TC-A-004 [OBSOLETE]" in report and diff_problems == [], report
    # SKILL.md allows the marker in the ID cell too; that must read as obsoleted, not deleted
    in_id = SAMPLE.replace("| TC-A-004 | R2 |", "| TC-A-004 [OBSOLETE] | R2 |")
    report, diff_problems = diff_tables(SAMPLE, in_id)
    assert "~ TC-A-004 [OBSOLETE]" in report and diff_problems == [], report
    # ...but a table holding the id both live and obsoleted is unreadable, not last-wins
    both = SAMPLE.replace("| TC-A-004 | R2 | Positive | gone |",
                          "| TC-A-004 | R2 | Positive | gone |\n"
                          "| TC-A-004 [OBSOLETE] | R2 | Positive | old |")
    report, diff_problems = diff_tables(SAMPLE, both)
    assert report == "" and any("both live and [OBSOLETE]" in p for p in diff_problems), \
        (report, diff_problems)
    edited = SAMPLE.replace("| saved | P2 | Y |", "| saved and logged | P0 | Y |")
    report, _ = diff_tables(SAMPLE, edited)
    assert "* TC-A-004: Expected Result, Priority" in report, report

    # A column OLD never had is announced once, never reported as a per-row change.
    without_auto = "\n".join(
        "|".join(line.split("|")[:9] + line.split("|")[10:]) if line.strip().startswith("|") else line
        for line in SAMPLE.splitlines())
    report, diff_problems = diff_tables(without_auto, SAMPLE)
    assert "new column: Automatable (not compared)" in report, report
    assert "* TC-" not in report and diff_problems == [], report
    assert diff_tables("nope", SAMPLE)[1] == ["--diff needs a markdown test case table in both files"]

    with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as f:
        f.write("# comment\n\nR1: dropdown reflects in L1\nR2\n")
        req_file = f.name
    assert read_requirements(req_file) == ["R1", "R2"], read_requirements(req_file)
    os.unlink(req_file)

    assert parse_table("no table here") == (None, [])

    # Several sections, several tables: every one of them is live test cases. Reading
    # only the first hid whole sections — and the duplicate ID across them with it.
    multi = SAMPLE + """
## Another feature

| ID | Req | Category | Test Case | Preconditions | Steps | Expected Result | Priority | Automatable | Evidence |
| -- | --- | -------- | --------- | ------------- | ----- | --------------- | -------- | ----------- | --- |
| TC-C-001 | R9 | Negative | second table | none | enter `7` | rejected | P1 | N | — |
| TC-A-004 | R9 | Positive | id reused across sections | none | enter `8` | saved | P2 | Y | — |
"""
    m_head, m_rows = parse_table(multi)
    assert len(m_rows) == 6, m_rows
    assert "duplicate ID: TC-A-004 appears 2 times" in lint(m_head, m_rows)

    # Same columns, different order: cells must follow the header name, not the index.
    swapped = SAMPLE + """
| ID | Category | Req | Test Case | Preconditions | Steps | Expected Result | Priority | Automatable | Evidence |
| -- | -------- | --- | --------- | ------------- | ----- | --------------- | -------- | ----------- | --- |
| TC-D-001 | Boundary | R9 | swapped columns | none | enter `0` | rejected | P1 | Y | — |
"""
    s_head, s_rows = parse_table(swapped)
    assert get(s_rows[-1], col(s_head, "category")) == "Boundary", s_rows[-1]
    assert get(s_rows[-1], col(s_head, "req")) == "R9", s_rows[-1]
    assert lint(s_head, s_rows) == [p for p in lint(*parse_table(SAMPLE))], "swapped row must not add lint noise"

    # Shared Req cells (`R1, R2`) contribute risk coverage to every listed requirement,
    # matching requirement_coverage() and goalrun's report.py.
    shared_cov_head = ["ID", "Req", "Category", "Priority", "Evidence"]
    shared_cov_rows = [
        ["TC-S-001", "R1", "Positive", "P0", "—"],
        ["TC-S-002", "R1, R2", "Boundary", "P1", "—"],
    ]
    cov, _ = coverage(shared_cov_head, shared_cov_rows, {})
    assert cov == [], cov

    # UTF-8 BOM files match goalrun.py and report.py (`utf-8-sig`).
    with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8-sig", delete=False) as f:
        f.write("R1: first\nR2\n")
        bom_req = f.name
    try:
        assert read_requirements(bom_req) == ["R1", "R2"], read_requirements(bom_req)
    finally:
        os.unlink(bom_req)

    # Round log: how the second-pass loop ended.
    tc_head = "| ID | Req | Test Case | Expected Result | Automatable |\n| - | - | - | - | - |\n"
    def case_table(*cases):
        return tc_head + "".join(f"| {i} | {q} | {t} | {e} | {a} |\n" for i, q, t, e, a in cases)

    def loop(table, log, reviewed=None):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "rounds.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("| Round | Status | Affected | Decision |\n| - | - | - | - |\n" + log)
            if reviewed is not None:
                with open(os.path.join(d, "reviewed.md"), "w", encoding="utf-8") as f:
                    f.write(reviewed)
            return check_rounds(*parse_table(table), path)

    c1 = ("TC-L-001", "R1", "saves", "saved", "Y")
    c2 = ("TC-L-002", "R2", "rejects", "rejected", "Y")
    live = case_table(c1, c2)
    done = "| 1 | merged | TC-L-001 | |\n| 2 | converged | — | |\n"
    report, probs, paused = loop(live, done, live)
    assert probs == [] and not paused and "converged at round 2" in report, (probs, report)
    assert any("no reviewed copy" in p for p in loop(live, done)[1])
    moved = case_table(c1, ("TC-L-002", "R2", "rejects", "accepted", "Y"))
    assert any("changed since review: TC-L-002" in p for p in loop(moved, done, live)[1])
    retitled = case_table(("TC-L-001", "R1", "saves it (not automatable: no sandbox)", "saved", "N"), c2)
    assert loop(retitled, done, live)[1] == [], "a title edit and a Y to N flip are not review changes"
    assert any("ends on merged" in p for p in loop(live, "| 1 | merged | R1 | |\n")[1])
    report, probs, paused = loop(live, "| 1 | merged | R1 | |\n| 2 | escalated | — | R1: is a draft saved? |\n")
    assert probs == [] and paused and "PAUSED at round 2 (escalated): R1: is a draft saved?" in report
    assert any("escalated needs a Decision" in p for p in loop(live, "| 1 | escalated | — | |\n")[1])
    same = "| 1 | merged | TC-L-001 | |\n| 2 | merged | R1 | |\n| 3 | merged | R1 | |\n| 4 | converged | — | |\n"
    probs = loop(live, same, live)[1]
    assert any(p.startswith("round 3: R1 changed in rounds 1 and 2") for p in probs), probs
    fixed = same.replace("| 3 | merged | R1 | |", "| 3 | rebuilt | R1 | R1 says a draft is saved |")
    assert loop(live, fixed, live)[1] == [], "rebuilding from the source is the fix"
    spread = "".join(f"| {n} | merged | R{n} | |\n" for n in range(1, 7)) + "| 7 | converged | — | |\n"
    assert any(p.startswith("round 6 ran after 5 rounds") for p in loop(live, spread, live)[1])
    stopped = ("".join(f"| {n} | merged | R{n} | |\n" for n in range(1, 6))
               + "| 6 | incomplete | — | R6 left unmerged |\n| 7 | merged | R7 | |\n| 8 | converged | — | |\n")
    assert any(p.startswith("round 7 ran after 5 rounds") for p in loop(live, stopped, live)[1]), \
        "being made to stop does not clear the count"
    tbd = case_table(c1, ("TC-L-002", "R2", "rejects", "TBD — requirement clarification needed", "N"))
    assert any("TC-L-002: frozen as TBD" in p for p in loop(tbd, done, tbd)[1])
    asked = done.replace("| 2 | converged | — | |", "| 2 | converged | — | TC-L-002 asked in step 8: reject or warn? |")
    assert loop(tbd, asked, tbd)[1] == [], "a frozen case named in a Decision has its question"
    assert any("converged but lists affected" in p for p in loop(live, "| 1 | converged | R1 | |\n", live)[1])
    assert any("merged but lists nothing" in p for p in loop(live, "| 1 | merged | — | |\n| 2 | converged | — | |\n", live)[1])
    assert any("follows a converged round" in p for p in loop(live, done + "| 3 | merged | R1 | |\n", live)[1])
    resume = "| 1 | escalated | — | R1? |\n| 2 | merged | R1 | |\n| 3 | converged | — | |\n"
    assert any("record the owner's answer" in p for p in loop(live, resume, live)[1])
    assert any("Round | Status | Affected | Decision" in p for p in loop(live, "") [1])
    assert "cannot read" in check_rounds(*parse_table(live), "/nonexistent/rounds.md")[1][0]
    with tempfile.TemporaryDirectory() as d:
        clean = ("| ID | Req | Category | Test Case | Preconditions | Steps | Expected Result | "
                 "Distinguishes from | Priority | Automatable | Evidence |\n" + "| - " * 11 + "|\n"
                 "| TC-L-001 | R1 | Negative | rejects | none | enter `0` | rejected | `>=` | P1 | Y | — |\n")
        for name, text in (("t.md", clean), ("rounds.md", "| Round | Status | Affected | Decision |\n"
                           "| - | - | - | - |\n| 1 | escalated | — | R1? |\n")):
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)
        import subprocess
        run = subprocess.run([sys.executable, os.path.abspath(__file__), os.path.join(d, "t.md"),
                              "--rounds", os.path.join(d, "rounds.md")], capture_output=True, text=True)
        assert run.returncode == PAUSED_EXIT and run.stdout.startswith("## Review loop"), run

    print("selfcheck ok")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", help="markdown file containing the test case table")
    ap.add_argument("--csv", metavar="PATH", help="also export the table as CSV")
    ap.add_argument("--requirements", metavar="PATH",
                    help="file of requirement IDs, one per line; reports which have no case")
    ap.add_argument("--diff", nargs=2, metavar=("OLD", "NEW"),
                    help="compare two test case tables by ID and exit")
    ap.add_argument("--rounds", metavar="PATH",
                    help="second-pass round log; exits 3 while the loop is paused")
    ap.add_argument("--selfcheck", action="store_true", help="run built-in tests and exit")
    args = ap.parse_args()

    if args.selfcheck:
        selfcheck()
        return 0

    if args.diff and args.rounds:
        ap.error("--rounds checks the table file, not --diff; run them separately")

    if args.diff:
        old, new = args.diff
        with open(old, encoding="utf-8-sig") as f:
            old_text = f.read()
        with open(new, encoding="utf-8-sig") as f:
            new_text = f.read()
        report, problems = diff_tables(old_text, new_text)
        if report:
            print(report)
        if problems:
            print("\n## Lint\n")
            for p in problems:
                print(f"- {p}")
        return 1 if problems else 0

    if not args.file:
        ap.error("file is required (or use --selfcheck / --diff)")

    with open(args.file, encoding="utf-8-sig") as f:
        text = f.read()
    headers, rows = parse_table(text)

    if not headers:
        print(f"no markdown table found in {args.file}", file=sys.stderr)
        return 1

    paused = False
    if args.rounds:
        loop, round_problems, paused = check_rounds(headers, rows, args.rounds)
        if loop:
            print(loop + "\n")
    else:
        round_problems = []

    print(summary(headers, rows))

    suppressed, problems = suppressions(text)
    cov_problems, notes = coverage(headers, rows, suppressed)
    problems += lint(headers, rows) + cov_problems + round_problems

    if args.requirements:
        req_problems, report = requirement_coverage(headers, rows, read_requirements(args.requirements))
        print()
        print(report)
        problems += req_problems

    if notes:
        print("\n## Accepted\n")
        for n in notes:
            print(f"- {n}")

    print("\n## Lint\n")
    if problems:
        for p in problems:
            print(f"- {p}")
    else:
        print("clean")

    if args.csv:
        to_csv(headers, rows, args.csv)
        print(f"\nCSV written: {args.csv}")

    return 1 if problems else PAUSED_EXIT if paused else 0


if __name__ == "__main__":
    sys.exit(main())
