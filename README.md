<div align="center">

<img src="docs/media/logo.svg" width="88" height="88" alt="Proveit">

# Proveit

Make your coding agent prove its work with real tests.

[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fxtieume%2Fproveit%2Fmain%2F.claude-plugin%2Fplugin.json&query=%24.version&label=version&color=6c63ff&style=flat-square)](.claude-plugin/plugin.json)
[![CI](https://github.com/xtieume/proveit/actions/workflows/test.yml/badge.svg)](https://github.com/xtieume/proveit/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/github/license/xtieume/proveit?color=2ea043&style=flat-square)](LICENSE)

<strong>English</strong> · <a href="README.vi.md">Tiếng Việt</a> · <a href="README.ja.md">日本語</a>

<a href="https://cdn.jsdelivr.net/gh/xtieume/proveit@67695681c56aa01aff64342491efffce9241bc58/docs/media/proveit-en.mp4"><img src="docs/media/proveit-en.gif" width="800" alt="Watch the video with sound"></a>

[Watch the video with sound](https://cdn.jsdelivr.net/gh/xtieume/proveit@67695681c56aa01aff64342491efffce9241bc58/docs/media/proveit-en.mp4)

</div>

## Features

- **Find hollow tests.** Goalrun plants a deliberate defect in your working files, checks whether your test catches it, then restores the files.
- **Trace tests to requirements.** Give each requirement an ID so you can see which test covers it.
- **Use your existing commands.** Goalrun Harness connects the project’s real test, build, and lint commands and checks the setup.
- **Turn specs and designs into tests.** Generate test cases from a spec or an approved Figma design.
- **Hand off a run.** Pass a named run and its checkpoint to another agent.
- **Review evidence in your language.** Generate an HTML report with verdicts and changes between runs. English and Vietnamese labels ship with Proveit, and translation files support other languages.
- **Attach evidence to test cases.** Link screenshots, logs, and other artifacts to checks in the report.

## A real Goalrun run

The discount test first checks only the return type. Goalrun disables the discount, the test still passes, and Goalrun reports **HOLLOW**. After the test checks the exact discounted price, it catches the same defect and earns **VERIFIED**.

<p align="center">
  <img src="docs/media/terminal.png" width="800" alt="Goalrun output showing HOLLOW followed by VERIFIED">
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/report-en-dark.png">
    <img src="docs/media/report-en-light.png" width="800" alt="Goalrun HTML report for the discount demo">
  </picture>
</p>

## How it works

<p align="center">
  <img src="docs/media/workflow-en.png" width="800" alt="Three steps from requirements to tests to verification">
</p>

## Skills

| Skill | Role |
| --- | --- |
| [`goalrun-harness`](.agents/skills/goalrun-harness/SKILL.md) | Reads your project to wire up its actual test, build and lint commands, then checks mechanically that setup is complete. |
| [`goalrun`](.agents/skills/goalrun/SKILL.md) | Turns a goal into a ledger of checks, builds each phase via an independent subagent, and refuses to say done until exit 0; also audits existing work. |
| [`normalize`](.agents/skills/normalize/SKILL.md) | Rewrites a casual, rambling request into a compact engineering prompt with explicit escalation and done criteria. |
| [`testcase`](.agents/skills/testcase/SKILL.md) | Generates test cases from specs or Figma, attacks its own output for gaps, implements automatable cases, and files failures. |
| [`docs-review`](.agents/skills/docs-review/SKILL.md) | Audits documentation against a spec with line-cited verdicts. |
| [`playwright-cdp`](.agents/skills/playwright-cdp/SKILL.md) | Pulls Notion pages and Slack threads (body, comments, attachments) into markdown via a logged-in browser. |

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

Also available for **Cursor, Antigravity, OpenCode, Gemini CLI, Devin CLI, Kimi Code, Hermes Agent, Muse, Pi, Factory Droid, GitHub Copilot CLI, and Qwen Code**. See the [installation guide](docs/install.md) for host-specific commands and single-skill setup.

After installing, ask your agent to write test cases for `spec.md`, then run `/goalrun` with the feature you want to build.

## Documentation

[Installation guide](docs/install.md) · [Architecture](docs/how-it-works.md) · [Runs, handoff and reports](docs/runs-and-reports.md) · [Contributing](docs/contributing.md) · [License](LICENSE)
