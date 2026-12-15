#!/usr/bin/env python3
"""Count and lint a markdown test case table, and optionally export it as CSV.

Counting rows by hand is the step a model gets wrong, so it is done here instead.
So is deciding whether the table is actually risk-covering or just happy-path heavy.

    python3 summarize.py "$TESTCASES"
    python3 summarize.py "$TESTCASES" --requirements "$GOAL_DIR/reqs.txt"
    python3 summarize.py "$TESTCASES" --csv "$TESTCASE_DIR/out.csv"
    python3 summarize.py --diff "$TESTCASE_DIR/previous.md" "$TESTCASES"
    python3 summarize.py "$TESTCASES" --rounds "$TESTCASE_DIR/rounds.md"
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

# Second-pass round log. A loop still finding gaps after this many rounds in a row is
# patching symptoms of a shared cause, so it must stop and ask before another round.
MATERIAL_ROUND_LIMIT = 5
ROUND_STATUSES = {"merged", "converged", "escalated", "incomplete"}
LOOP_ENDS = {"converged", "escalated", "incomplete"}
STOPS = {"escalated", "incomplete"}
ROUND_LOG_COLUMNS = ["round", "status", "note"]
TBD_MARK = "TBD — requirement clarification needed"
# Changes that do not reopen review: a reworded title, and step 7 flipping Automatable Y to N.
NON_MATERIAL = {"test case", "automatable"}
COLUMN_ALIASES = {"expected": "expected result", "requirement": "req"}
# An expected result kept after it changed twice, bound to its value, with the reason:
#   <!-- settled: TC-CART-005 = `discount 101000` — R3 says "round half up" -->
# A value that itself holds backticks is wrapped in double backticks: ``HTTP `409` ``.
SETTLED_RE = re.compile(r"<!--\s*settled:(?P<body>.*?)-->", re.DOTALL)
SETTLED_REASON = re.compile(r"^\s+(?:—|–|-{1,2})\s+(?P<reason>\S.*)$", re.DOTALL)


def _code_span(text):
    """Return (content, rest) for a Markdown code span opening `text`, else None.

    The closing run has exactly as many backticks as the opening one, so a value may
    hold any shorter or longer run; one space padding both ends is stripped.
    """
    n = len(text) - len(text.lstrip("`"))
    if not n:
        return None
    close = re.compile(r"(?<!`)`{%d}(?!`)" % n).search(text, n)
    if not close:
        return None
    content = text[n:close.start()]
    if len(content) > 2 and content[0] == content[-1] == " " and content.strip():
        content = content[1:-1]
    return content, text[close.end():]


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
    by_name = {_canon(h): c for h, c in zip(headers, row)}
    return [by_name.get(_canon(h), "") for h in canonical]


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


def settled_cases(text):
    """Return ({case ID: settled expected result}, problems) for the settled comments."""
    found, problems = {}, []
    for m in SETTLED_RE.finditer(text):
        key, _, rest = m.group("body").strip().partition("=")
        span = _code_span(rest.strip())
        reason = SETTLED_REASON.match(span[1]) if span else None
        if not key.strip() or not span or not span[0] or not reason:
            problems.append(f"settled: {key.strip() or '?'} — write it as settled: <ID> = "
                            f"`<expected result>` — <the requirement text that decides it>")
        else:
            found[key.strip()] = span[0]
    return found, problems


def _prefixed(note, prefix):
    return note.lower().startswith(prefix) and bool(note[len(prefix):].strip())


def _frozen(value):
    """The documented TBD marker, alone or followed by its question."""
    return value == TBD_MARK or value.startswith(TBD_MARK + " ")


def _canon(header):
    h = header.strip().lower()
    return COLUMN_ALIASES.get(h, h)


def _read(path):
    """Return (text, problem) for a file the round check needs."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read(), None
    except OSError as e:
        return None, f"cannot read {path}: {e.strerror}"
    except UnicodeDecodeError:
        return None, f"cannot read {path}: not UTF-8 text"


def _snapshot(text, where):
    """Return ({id: {canonical column: cell}}, problems) for every case table in the text.

    Each section keeps its own columns, so a field only a later section carries is still
    compared, and a section that names one column twice is reported rather than merged.
    """
    tables = []
    for block in _blocks(text):
        if len(block) < 3 or not _is_separator(block[1]):
            continue
        headers = _cells(block[0])
        canon = [_canon(h) for h in headers]
        if "id" in canon and not ("round" in canon and "status" in canon):
            tables.append((headers, canon, block[2:]))
    # the tables parse_table reads: every one with a Priority column, else the biggest
    chosen = [t for t in tables if "priority" in t[1]]
    if not chosen and tables:
        chosen = [max(tables, key=lambda t: len(t[2]))]
    out, problems, found = {}, [], bool(chosen)
    for headers, canon, lines in chosen:
        if "expected result" not in canon:
            problems.append(f"{where}: a table has no Expected Result column")
        problems += [f"{where}: column {c} appears twice in one table"
                     for c, k in Counter(canon).items() if k > 1]
        for line in lines:
            r = _cells(line)
            cells = {c: get(r, i) for i, c in enumerate(canon)}
            key = cells.get("id", "").replace(OBSOLETE, "").strip()
            if not key:
                continue
            if key in out:
                problems.append(f"{where}: duplicate ID {key}")
            cells["obsolete"] = "y" if is_obsolete(headers, r) else ""
            out[key] = cells
    if not found:
        problems.append(f"{where}: no test case table (a header row with ID, a divider and at "
                        f"least one case)")
    return out, problems


def round_delta(old, new):
    """Return what changed between two snapshots: added, changed, deleted, the cases whose
    only change is a title or Automatable, {id: new expected result}, and moved columns."""
    o, n = old, new
    o_cols = set().union(*(r.keys() for r in o.values())) if o else set()
    n_cols = set().union(*(r.keys() for r in n.values())) if n else set()
    added = [k for k in n if k not in o]
    deleted = [k for k in o if k not in n]
    changed, minor, expected = [], [], {}
    for k in (k for k in n if k in o):
        moved = {c for c in o_cols | n_cols if o[k].get(c, "") != n[k].get(c, "")}
        flip = (o[k].get("automatable", "").strip(), n[k].get("automatable", "").strip())
        if "automatable" in moved and flip != ("Y", "N"):
            moved.add("automatable only Y to N is exempt")
        if moved - NON_MATERIAL:
            changed.append(k)
        elif moved:
            minor.append(k)
        if o[k].get("expected result", "") != n[k].get("expected result", ""):
            expected[k] = n[k].get("expected result", "")
    return added, changed, deleted, minor, expected, sorted(o_cols ^ n_cols)


def _round_tables(text):
    tables = []
    for block in _blocks(text):
        if len(block) < 3 or not _is_separator(block[1]):
            continue
        headers = [h.lower() for h in _cells(block[0])]
        if "round" in headers and "status" in headers:
            tables.append((headers, [_cells(l) for l in block[2:]]))
    return tables


def check_rounds(headers, rows, text, log_path):
    """Return (report, problems) for the second-pass round log against the table.

    Each round n has a snapshot `round-<n>.md` beside the log, taken before its findings
    were merged; what the round changed is measured between consecutive snapshots and the
    live table, never taken from the log. The loop has no fixed cap but three ways to end
    — converged, escalated, incomplete — and the log must show which.
    """
    log_text, err = _read(log_path)
    if err:
        return "", [f"--rounds: {err}"]
    tables = _round_tables(log_text)
    if len(tables) != 1:
        return "", [f"--rounds: {log_path} needs exactly one table with Round | Status | Note "
                    f"columns, found {len(tables)}"]
    cols, log = tables[0]
    if cols != ROUND_LOG_COLUMNS:
        return "", [f"--rounds: round log columns are {' | '.join(cols)} — use Round | Status | Note"]
    if not log:
        return "", [f"--rounds: {log_path} logs no round"]

    folder = os.path.dirname(os.path.abspath(log_path))
    problems, rounds = [], []
    for n, cells in enumerate(log, 1):
        r = dict(zip(cols, cells))
        status = r.get("status", "").strip().lower()
        if len(cells) != len(cols):
            problems.append(f"round log row {n}: {len(cells)} cells for {len(cols)} columns")
        if r.get("round", "").strip() != str(n):
            problems.append(f"round log row {n}: Round is '{r.get('round', '')}' — number the "
                            f"rounds 1, 2, 3 … in order")
        if status not in ROUND_STATUSES:
            problems.append(f"round {n}: unknown Status '{r.get('status', '')}' "
                            f"(use {', '.join(sorted(ROUND_STATUSES))})")
        snap = os.path.join(folder, f"round-{n}.md")
        snap_text, err = _read(snap)
        if err:
            problems.append(f"round {n}: {err} — copy the table to {snap} before merging the "
                            f"round's findings")
            continue
        table, snap_problems = _snapshot(snap_text, snap)
        problems += snap_problems
        rounds.append((n, status, r.get("note", "").strip(), table))
    final, final_problems = _snapshot(text, "the table")
    problems += final_problems
    if problems:
        return "", problems

    settled, problems = settled_cases(text)
    streak, history, hot, prev = 0, {}, Counter(), ""
    for k, (n, status, note, table) in enumerate(rounds):
        after = rounds[k + 1][3] if k + 1 < len(rounds) else final
        nxt = rounds[k + 1][2] if k + 1 < len(rounds) else ""
        deleted = round_delta(table, after)[2]
        if status == "converged" and _prefixed(nxt, "reopened:"):
            # the table at convergence was not snapshotted; what changed before the
            # reopened round is that round's stated reason, not this round's merge
            after = table
        if _prefixed(note, "reopened:"):
            history.clear()  # an updated requirement starts every case's history afresh
        added, changed, _, minor, expected, columns = round_delta(table, after)
        material = bool(added or changed or deleted or columns)
        if prev == "converged" and not _prefixed(note, "reopened:"):
            problems.append(f"round {n} follows a converged round — its Note must start "
                            f"`reopened:` with why the table changed after review")
        if prev == "escalated" and not _prefixed(note, "owner:"):
            problems.append(f"round {n} resumes after escalated — its Note must start `owner:` "
                            f"with the owner's answer")
        for tc in deleted:
            problems.append(f"round {n}: {tc} was deleted — IDs are permanent, mark it "
                            f"{OBSOLETE} instead")
        if columns:
            problems.append(f"round {n}: columns changed ({', '.join(columns)}) — keep the "
                            f"table's columns fixed during review")
        if status == "converged" and material:
            problems.append(f"round {n}: logged converged but added {len(added)} and changed "
                            f"{len(changed)} cases — a converged round adds and changes nothing")
        if status == "merged" and not (material or minor):
            problems.append(f"round {n}: logged merged but changed no case — log it converged")
        if status in STOPS:
            if material or minor:
                problems.append(f"round {n}: logged {status} but the table changed — a stopped "
                                f"round merges nothing and lists its findings in its Note")
            if not note:
                problems.append(f"round {n}: {status} needs a Note — the question for the owner "
                                f"or what was left unmerged")
        if status not in STOPS and streak >= MATERIAL_ROUND_LIMIT:
            problems.append(f"round {n} ran after {MATERIAL_ROUND_LIMIT} rounds that kept finding "
                            f"gaps — log it escalated, group the gaps by requirement and ask the "
                            f"requirement owner before another round")
            streak = 0
        # only asking the owner clears the count; being made to stop does not
        if status == "escalated":
            streak = 0
        elif material:
            streak += 1
        elif status != "incomplete":
            streak = 0
        for tc in added + changed:
            for req in _split_reqs(after.get(tc, {}).get("req", "")):
                hot[req] += 1
        for tc, value in expected.items():
            history.setdefault(tc, []).append((n, value, prev == "escalated"))
        prev = status
    if prev not in LOOP_ENDS:
        problems.append(f"round log ends on '{prev}' — run another round, or log escalated "
                        f"(asking the owner) or incomplete (made to stop)")

    for tc, value in settled.items():
        if tc not in final:
            problems.append(f"settled: {tc} is not a case in the table")
        elif final[tc].get("expected result", "") != value:
            problems.append(f"settled: {tc} settles `{value}` but the table says "
                            f"`{final[tc].get('expected result', '')}`")
    for tc, changes in history.items():
        row = final.get(tc)
        if len(changes) < 2 or row is None or row["obsolete"] or tc in settled:
            continue
        if changes[-1][2]:
            continue  # last set by the round that carried the owner's answer
        where = ", ".join(str(n) for n, _, _ in changes)
        rewritten = [n for n, v, owner in changes[2:] if not owner and not _frozen(v)]
        if rewritten:
            problems.append(f"{tc}: expected result rewritten in round "
                            f"{', '.join(map(str, rewritten))} after changing twice — the only "
                            f"third change is the freeze")
        if not (_frozen(row.get("expected result", ""))
                and row.get("automatable", "").strip() == "N"):
            problems.append(f"{tc}: expected result changed in rounds {where} — re-derive it from "
                            f"the requirement text and record settled: {tc} = `<value>` — <text>, "
                            f"or set it to `{TBD_MARK}` with Automatable N and ask the owner")

    out = ["## Rounds", "", f"rounds: {len(rounds)}   last: {prev}"]
    if hot:
        out.append("most changed: " + ", ".join(f"{k} ({v})" for k, v in hot.most_common(3)))
    return "\n".join(out), problems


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

    # Round log: deltas come from the snapshots, not from what the log claims.
    def table(*cases):
        head = "| ID | Req | Expected | Automatable |\n| - | - | - | - |\n"
        return head + "".join(f"| {i} | {r} | {e} | {a} |\n" for i, r, e, a in cases)

    def rounds(final, snaps, log, extra=""):
        with tempfile.TemporaryDirectory() as d:
            for n, snap in enumerate(snaps, 1):
                with open(os.path.join(d, f"round-{n}.md"), "w", encoding="utf-8") as f:
                    f.write(snap)
            path = os.path.join(d, "rounds.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("| Round | Status | Note |\n| - | - | - |\n" + log)
            text = final + extra
            return check_rounds(*parse_table(text), text, path)

    a1 = ("TC-R-001", "R1", "saved", "Y")
    a2 = ("TC-R-001", "R1", "rejected", "Y")
    a3 = ("TC-R-001", "R1", "saved twice", "Y")
    tbd = ("TC-R-001", "R1", "TBD — requirement clarification needed", "N")
    b1 = ("TC-R-002", "R2", "kept", "Y")
    t1, t2 = table(a1), table(a1, b1)
    report, probs = rounds(t2, [t1, t2], "| 1 | merged | |\n| 2 | converged | |\n")
    assert probs == [] and "R2 (1)" in report, (probs, report)
    _, probs = rounds(t2, [t1], "| 1 | converged | |\n")
    assert any("logged converged but added 1" in p for p in probs), "a lone converged row is checked"
    _, probs = rounds(t2, [], "| 1 | converged | |\n")
    assert any("copy the table to" in p for p in probs), probs
    _, probs = rounds(t2, [t1, t2], "| 1 | merged | |\n")
    assert any("ends on 'merged'" in p for p in probs), probs
    _, probs = rounds(t1, [t1, t1], "| 1 | merged | |\n| 2 | converged | |\n")
    assert any("logged merged but changed no case" in p for p in probs), probs
    flip = [table(a1), table(a2), table(a3)]
    _, probs = rounds(table(a3), flip, "| 1 | merged | |\n| 2 | merged | |\n| 3 | converged | |\n")
    assert any(p.startswith("TC-R-001: expected result changed in rounds 1, 2") for p in probs), probs
    frozen = flip + [table(tbd)]
    log4 = "| 1 | merged | |\n| 2 | merged | |\n| 3 | merged | |\n| 4 | converged | |\n"
    assert rounds(table(tbd), frozen, log4)[1] == [], "a frozen TBD case is the fix"
    late = [table(a1), table(a2), table(a3), table(a1)]
    _, probs = rounds(table(tbd), late + [table(tbd)], log4.replace("| 4 | converged", "| 4 | merged")
                      + "| 5 | converged | |\n")
    assert any("rewritten in round 3" in p for p in probs), "a third rewrite before the freeze"
    settled = "\n<!-- settled: TC-R-001 = `saved twice` — R1 says saved twice -->\n"
    assert rounds(table(a3), flip, "| 1 | merged | |\n| 2 | merged | |\n| 3 | converged | |\n",
                  settled)[1] == [], "a settled comment keeps a re-derived value"
    grow = [table(*[(f"TC-R-{i:03}", "R1", "x", "Y") for i in range(1, n + 1)]) for n in range(1, 8)]
    six = "".join(f"| {n} | merged | |\n" for n in range(1, 7)) + "| 7 | converged | |\n"
    _, probs = rounds(grow[6], grow[:7], six)
    assert any(p.startswith("round 6 ran after 5 rounds") for p in probs), probs
    esc = "".join(f"| {n} | merged | |\n" for n in range(1, 6)) + "| 6 | escalated | asked R1 owner |\n"
    assert rounds(grow[5], grow[:6], esc)[1] == [], "escalating after five rounds is the fix"
    _, probs = rounds(grow[6], grow[:6], esc)
    assert any("logged escalated but the table changed" in p for p in probs), probs
    resumed = esc + "| 7 | merged | owner: |\n| 8 | converged | |\n"
    _, probs = rounds(grow[6], grow[:7] + [grow[6]], resumed)
    assert any("must start `owner:`" in p for p in probs), probs
    _, probs = rounds(t2, [t1, t2], "| x | merged | |\n| 2 | converged |\n")
    assert any("Round is 'x'" in p for p in probs) and any("2 cells for 3" in p for p in probs), probs
    _, probs = rounds(t2, [t1, t2, t2], "| 1 | merged | |\n| 2 | converged | |\n| 3 | converged | |\n")
    assert any("follows a converged round" in p for p in probs), probs
    titled = "| ID | Test Case | Expected |\n| - | - | - |\n| TC-R-001 | {} | saved |\n"
    assert rounds(titled.format("new title"), [titled.format("old")], "| 1 | converged | |\n")[1] == [], \
        "rewording a title alone converges"
    _, probs = rounds(titled.format("[OBSOLETE] old"), [titled.format("old")], "| 1 | converged | |\n")
    assert any("logged converged" in p for p in probs), "obsoleting a case is a change"
    wrong = "\n<!-- settled: TC-R-001 = `pending` — R1 says pending -->\n"
    _, probs = rounds(table(a3), flip, "| 1 | merged | |\n| 2 | merged | |\n| 3 | converged | |\n", wrong)
    assert any("settles `pending` but the table says" in p for p in probs), "settled binds its value"
    junk = ("TC-R-001", "R1", "TBDonsense", "N")
    _, probs = rounds(table(junk), flip + [table(junk)], log4)
    assert any("changed in rounds" in p for p in probs), "only the documented TBD marker freezes"
    inc = "".join(f"| {n} | merged | |\n" for n in range(1, 6)) + "| 6 | incomplete | left R1 |\n"
    _, probs = rounds(grow[6], grow[:6] + [grow[5], grow[6]], inc + "| 7 | merged | |\n| 8 | converged | |\n")
    assert any(p.startswith("round 7 ran after 5 rounds") for p in probs), "incomplete does not reset"
    aliased = "| ID | Expected Result | Distinguishes from |\n| - | - | - |\n| TC-R-001 | saved | x |\n"
    _, probs = rounds(table(a2), [aliased], "| 1 | converged | |\n")
    assert any("logged converged" in p for p in probs), "an alias rename does not hide a change"
    assert any("columns changed" in p for p in probs), "a dropped column is a change"
    _, probs = rounds(t1, [t2, t1], "| 1 | merged | |\n| 2 | converged | |\n")
    assert any("TC-R-002 was deleted" in p for p in probs), probs
    _, probs = rounds(table(a1, a1), [t1], "| 1 | converged | |\n")
    assert any("duplicate ID TC-R-001" in p for p in probs), probs
    flip_auto = ("TC-R-001", "R1", "saved", "N")
    assert rounds(table(flip_auto), [t1], "| 1 | converged | |\n")[1] == [], "step 7 Y→N is not review"
    retitled = titled.format("new title")
    _, probs = rounds(retitled, [titled.format("old")], "| 1 | escalated | asked |\n")
    assert any("stopped round merges nothing" in p for p in probs), "a stopped round changes nothing"
    with tempfile.TemporaryDirectory() as d:
        bad = os.path.join(d, "rounds.md")
        with open(bad, "wb") as f:
            f.write(b"\xff")
        assert "not UTF-8" in check_rounds(*parse_table(t1), t1, bad)[1][0]
        with open(bad, "w", encoding="utf-8") as f:
            f.write("| Round | Status |\n| - | - |\n| 1 | converged |\n")
        assert "use Round | Status | Note" in check_rounds(*parse_table(t1), t1, bad)[1][0]
    # converged, then step 3 updates a case for a new requirement and the loop reopens
    reopen = "| 1 | converged | |\n| 2 | converged | reopened: R1 changed upstream |\n"
    assert rounds(table(a2), [table(a1), table(a2)], reopen)[1] == [], "edits before reopening"
    # frozen TBD, escalated, then the owner's answer sets the value
    owner = flip[:2] + [table(tbd), table(tbd), table(a3)]
    olog = ("| 1 | merged | |\n| 2 | merged | |\n| 3 | escalated | R1: saved or rejected? |\n"
            "| 4 | merged | owner: saved twice |\n| 5 | converged | |\n")
    assert rounds(table(a3), owner, olog)[1] == [], "the owner's answer may replace the freeze"
    dash = ("TC-R-001", "R1", "Denied — expired", "Y")
    cited = "\n<!-- settled: TC-R-001 = `Denied — expired` — R1 gives this exact text -->\n"
    assert rounds(table(dash), [table(a1), table(a2), table(dash)],
                  "| 1 | merged | |\n| 2 | merged | |\n| 3 | converged | |\n", cited)[1] == [], \
        "a settled value may contain a dash"
    two = ("| ID | Req | Expected Result | Priority |\n| - | - | - | - |\n| TC-R-001 | R1 | saved | P1 |\n\n"
           "| ID | Req | Expected | Priority |\n| - | - | - | - |\n| TC-R-002 | R1 | {} | P1 |\n")
    _, probs = rounds(two.format("rejected"), [two.format("saved")], "| 1 | converged | |\n")
    assert any("logged converged" in p for p in probs), "an alias in a later section hides nothing"
    _, probs = rounds(t1, ["| ID | Expected |\n| - | - |\n"], "| 1 | converged | |\n")
    assert any("no test case table" in p for p in probs), probs
    retag = [table(a1), table(a2), table(("TC-R-001", "R2", "rejected", "Y"))]
    report, _ = rounds(retag[2], retag, "| 1 | merged | |\n| 2 | merged | |\n| 3 | converged | |\n")
    assert "R1 (1)" in report and "R2 (1)" in report, report
    _, probs = rounds(grow[6], grow[:7] + [grow[6]], resumed)
    assert any("must start `owner:`" in p for p in probs), "a bare owner: is no answer"
    needless = ("TC-R-001", "R1", "TBD — requirement clarification neededness", "N")
    _, probs = rounds(table(needless), flip + [table(needless)], log4)
    assert any("changed in rounds" in p for p in probs), "the marker is matched literally"
    # an updated requirement reopens review and starts each case's history afresh
    pend = ("TC-R-001", "R1", "pending", "Y")
    old_spec = [table(a1), table(a2), table(pend), table(a3)]
    rlog = ("| 1 | merged | |\n| 2 | merged | |\n| 3 | converged | |\n"
            "| 4 | converged | reopened: R1 updated to saved twice |\n")
    assert rounds(table(a3), old_spec, rlog)[1] == [], "a reopened requirement resets history"
    ticks = ("TC-R-001", "R1", "HTTP `409` with code `EXPIRED`", "Y")
    cite = "\n<!-- settled: TC-R-001 = `` HTTP `409` with code `EXPIRED` `` — R1 gives this response -->\n"
    assert rounds(table(ticks), [table(a1), table(a2), table(ticks)],
                  "| 1 | merged | |\n| 2 | merged | |\n| 3 | converged | |\n", cite)[1] == [], \
        "a settled value may contain backticks"
    sect = ("| ID | Expected Result | Priority |\n| - | - | - |\n| TC-R-001 | saved | P1 |\n\n"
            "| ID | Expected Result | Channel | Priority |\n| - | - | - | - |\n"
            "| TC-R-002 | saved | {} | P1 |\n")
    _, probs = rounds(sect.format("web"), [sect.format("app")], "| 1 | converged | |\n")
    assert any("logged converged" in p for p in probs), "a field only a later section has counts"
    dup = sect.replace("| ID | Expected Result | Channel |", "| ID | Expected Result | Expected |")
    _, probs = rounds(dup.format("x"), [dup.format("x")], "| 1 | converged | |\n")
    assert any("appears twice in one table" in p for p in probs), probs
    n_to_y = [table(("TC-R-001", "R1", "saved", "N")), t1]
    assert rounds(t1, n_to_y, "| 1 | merged | |\n| 2 | converged | |\n")[1] == [], "N to Y is a merge"
    gone = "| 1 | converged | |\n| 2 | converged | reopened: R2 dropped |\n"
    _, probs = rounds(t1, [t2, t1], gone)
    assert any("TC-R-002 was deleted" in p for p in probs), "IDs stay permanent across a reopen"
    md = ("TC-R-001", "R1", "pending", "Y")
    mdcite = "\n<!-- settled: TC-R-001 = `pending` — R1 lists `pending` — wait for a retry -->\n"
    assert rounds(table(md), [table(a1), table(a2), table(md)],
                  "| 1 | merged | |\n| 2 | merged | |\n| 3 | converged | |\n", mdcite)[1] == [], \
        "a citation may hold inline code and a dash"
    wide = "\n<!-- settled: TC-R-001 = `` HTTP `409` with code `EXPIRED` `` — R1 gives this response -->\n"
    assert rounds(table(ticks), [table(a1), table(a2), table(ticks)],
                  "| 1 | merged | |\n| 2 | merged | |\n| 3 | converged | |\n", wide)[1] == [], \
        "double backticks wrap a value that holds backticks"
    side = ("\n| ID | Source |\n| - | - |\n| TC-R-001 | spec §2 |\n"
            "\n| ID | Verdict | Problem | Suggested fix |\n| - | - | - | - |\n| TC-R-001 | weak | x | y |\n")
    cases = "| ID | Expected Result | Priority |\n| - | - | - |\n| TC-R-001 | saved | P1 |\n"
    assert rounds(cases + side, [cases + side], "| 1 | converged | |\n")[1] == [], \
        "ancillary tables with an ID column are not case tables"
    flip_log = "| 1 | merged | |\n| 2 | converged | |\n"
    assert rounds(table(flip_auto), [t1, table(flip_auto)], flip_log)[1] == [], "a Y→N round may be merged"
    lit = ("TC-R-001", "R1", "Show literal ``` — then retry", "Y")
    litcite = "\n<!-- settled: TC-R-001 = `` Show literal ``` — then retry `` — R1 gives the exact message -->\n"
    assert rounds(table(lit), [table(a1), table(a2), table(lit)],
                  "| 1 | merged | |\n| 2 | merged | |\n| 3 | converged | |\n", litcite)[1] == [], \
        "a longer backtick run inside the span does not close it"
    assert _code_span("`a` — x") == ("a", " — x") and _code_span("`` `b` `` — x") == ("`b`", " — x")
    assert _code_span("`open") is None and _code_span("plain") is None
    assert "cannot read" in check_rounds(*parse_table(t1), t1, "/nonexistent/rounds.md")[1][0]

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
                    help="second-pass round log, with round-<n>.md snapshots beside it")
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

    print(summary(headers, rows))

    suppressed, problems = suppressions(text)
    cov_problems, notes = coverage(headers, rows, suppressed)
    problems += lint(headers, rows) + cov_problems

    if args.requirements:
        req_problems, report = requirement_coverage(headers, rows, read_requirements(args.requirements))
        print()
        print(report)
        problems += req_problems

    if args.rounds:
        report, round_problems = check_rounds(headers, rows, text, args.rounds)
        if report:
            print()
            print(report)
        problems += round_problems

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

    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
