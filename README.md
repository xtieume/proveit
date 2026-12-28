<p align="right">
  <strong>English</strong> · <a href="README.vi.md">Tiếng Việt</a> · <a href="README.ja.md">日本語</a>
</p>

# proveit

**Your agent says done. Make it prove it.**

[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fxtieume%2Fproveit%2Fmain%2F.claude-plugin%2Fplugin.json&query=%24.version&label=version&color=6c63ff&style=flat-square)](.claude-plugin/plugin.json)
[![CI](https://github.com/xtieume/proveit/actions/workflows/test.yml/badge.svg)](https://github.com/xtieume/proveit/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/github/license/xtieume/proveit?color=2ea043&style=flat-square)](LICENSE)

`proveit` is a set of agent skills for coding agents (Claude Code, Codex, ZCode, Cursor, Antigravity, Gemini CLI, and more). It pins every requirement to an ID, turns each one into a real test in your repo's own framework, builds until the ledger exits 0 — then **breaks your code on purpose** to prove each test actually catches the bug it guards.

[Get started](#get-started) · [Hollow test example](#catching-a-hollow-test) · [How it works](#how-it-works) · [Skills](#skills) · [Install](#install) · [Architecture](docs/how-it-works.md)

## Get started

Install the plugin (Claude Code shown; [other hosts below](#install)):

```bash
claude plugin marketplace add xtieume/proveit
claude plugin install proveit@proveit-marketplace
```

Then in your repo:

1. Point your agent at a spec: *"write test cases for spec.md"*.
2. Hand off the build: *"/goalrun build the export feature and don't stop until it's done"*.

> [!TIP]
> On Claude Code, prefix with `/goal` so the agent keeps iterating until the condition holds:
>
> `/goal /goalrun build the export feature — done when whole-ledger --verify exits 0 with current evidence`
>
> Already think a task is finished? Ask *"is this actually done?"* — `goalrun` audits the work against its ledger and lists every red row.

## Catching a hollow test

Green tests do not prove your code is protected. A test that only checks a return type stays green even when the feature is broken.

Here is real output from `goalrun.py --verify` on a 10% discount rule (`REQ-DISC-01`). The ledger plants a deliberate break (`return int(subtotal_cents * 0.9)` -> `return subtotal_cents`) and re-runs the test suite:

```text
$ python3 "$GOALRUN" --run discount-demo --token "$TOKEN" --verify
REQ-DISC-01  PASS  Apply 10% discount when subtotal >= 100 — OK

1 break row(s); a check takes 0.3s–0.3s; proof ≈ 0.6s
HOLLOW REQ-DISC-01 — check still passed after break; it does not test what it claims

NOT DONE — the ledger is not proven
```

The test (`assertIsInstance(total_cents(12000), int)`) stayed green on broken code, so `goalrun` rejected it with `HOLLOW` (exit 1) and restored the file byte-for-byte. Replacing it with `assertEqual(total_cents(12000), 10800)` produces:

```text
$ python3 "$GOALRUN" --run discount-demo --token "$TOKEN" --verify
REQ-DISC-01  PASS  Apply 10% discount when subtotal >= 100 — OK

1 break row(s); a check takes 0.2s–0.2s; proof ≈ 0.5s
VERIFIED REQ-DISC-01 — FAILED (failures=1)

DONE — the ledger passes and every break was caught
```

Only a test that fails for the right reason counts. `--verify` flags `HOLLOW` (passed under break), `CRASHED` (program failed to load), `RAN NOTHING` (zero tests executed), and `FLAKY` (failure did not repeat) — all exit 1.

## How it works

Each stage passes explicit IDs to the next and fails loudly instead of passing in silence. Use any stage alone or chain all three:

| Stage | Skill | Produces |
| ----- | ----- | -------- |
| 1. Require | `docs-review` | Atomic `REQ-` IDs, each a yes/no question citing its source line |
| 2. Test | `testcase` | `TC-` IDs traced to a `REQ-`, implemented in your repo's test framework |
| 3. Build & prove | `goalrun` | Phase-by-phase implementation until the ledger exits 0 and `--verify` proves every check bites |

See [How these skills work](docs/how-it-works.md) for four Mermaid diagrams covering the pipeline, row decision rules, mutation verification, and cross-agent handoff.

## Skills

Each skill links to its `SKILL.md` reference (triggers, workflow, flags, scripts).

| Group | Skill | Does | Trigger |
| ----- | ----- | ---- | ------- |
| Build | [`goalrun-harness`](.agents/skills/goalrun-harness/SKILL.md) | Sets up feature folders, rules, and lifecycle skills from planning through PR/MR, CI, and release (GitHub or GitLab) | *"set up this project for Goalrun"* |
| Build | [`goalrun`](.agents/skills/goalrun/SKILL.md) | Turns a goal into a ledger of checks, builds each phase via an independent subagent, and refuses to say done until exit 0; also audits existing work | *"build X and don't stop until it's done"*, *"is this actually done?"* |
| Build | [`normalize`](.agents/skills/normalize/SKILL.md) | Rewrites a casual, rambling request into a compact engineering prompt with explicit escalation and done criteria | *"rewrite this prompt for /goalrun"* |
| Verify | [`testcase`](.agents/skills/testcase/SKILL.md) | Generates test cases from specs or Figma, attacks its own output for gaps, implements automatable cases, and files failures | *"write test cases for…"* |
| Verify | [`docs-review`](.agents/skills/docs-review/SKILL.md) | Audits documentation against a spec with line-cited verdicts | *"review the docs against spec.md"* |
| Capture | [`playwright-cdp`](.agents/skills/playwright-cdp/SKILL.md) | Pulls Notion pages and Slack threads (body, comments, attachments) into markdown via a logged-in browser | *"read this Notion page"*, *"pull this Slack thread"* |

All scripts use Python 3 or Node stdlib with no install step except `playwright-cdp` (`cd .agents/skills/playwright-cdp/scripts && npm install`).

## Install

**Claude Code**

```bash
claude plugin marketplace add xtieume/proveit
claude plugin install proveit@proveit-marketplace
```

**Codex app / CLI**

```bash
codex plugin marketplace add xtieume/proveit
codex plugin add proveit@proveit-marketplace
```

**ZCode**

```bash
zcode plugin marketplace add xtieume/proveit
zcode plugin install proveit@proveit-marketplace
```

Also packaged for **Cursor, Antigravity, OpenCode, Gemini CLI, Devin CLI, Kimi Code, Hermes Agent, Muse, Pi, Factory Droid, GitHub Copilot CLI, and Qwen Code**, plus single-skill installs and native symlinks. See the full [Installation guide](docs/install.md).

## Runs, handoff, and reports

Each goal lives in a named run under `.testcases/runs/<id>/` (outside git). Multiple agents can hand off a run via `init`, `resume`, `checkpoint`, and `release` lease tokens, and `goalrun report` builds a standalone HTML report with diffed history and `$GOALRUN_ARTIFACTS` evidence (`IMG`, `VID`, `LOG`, `API`, `FILE`, `PDF`).

See [Runs, handoff, and reports](docs/runs-and-reports.md) for commands and options.

## Contributing

See [Contributing and repository layout](docs/contributing.md) for house rules, adding a skill (`python3 scripts/sync_plugins.py`), automated release versioning, and the directory map.

## License

[MIT](LICENSE)
