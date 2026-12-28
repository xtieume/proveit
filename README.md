<div align="center">

<img src="docs/media/logo.svg" width="88" height="88" alt="Proveit">

# Proveit

**Your agent says done. Make it prove it.**

Proveit gives your coding agent a workflow for turning requirements into tests and checking that those tests catch bugs.

[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fxtieume%2Fproveit%2Fmain%2F.claude-plugin%2Fplugin.json&query=%24.version&label=version&color=6c63ff&style=flat-square)](.claude-plugin/plugin.json)
[![CI](https://github.com/xtieume/proveit/actions/workflows/test.yml/badge.svg)](https://github.com/xtieume/proveit/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/github/license/xtieume/proveit?color=2ea043&style=flat-square)](LICENSE)

<strong>English</strong> · <a href="README.vi.md">Tiếng Việt</a> · <a href="README.ja.md">日本語</a>

<a href="https://cdn.jsdelivr.net/gh/xtieume/proveit@67695681c56aa01aff64342491efffce9241bc58/docs/media/proveit-en.mp4"><img src="docs/media/proveit-en.gif" width="800" alt="Watch the video with sound"></a>

[Watch the video with sound](https://cdn.jsdelivr.net/gh/xtieume/proveit@67695681c56aa01aff64342491efffce9241bc58/docs/media/proveit-en.mp4)

</div>

A test can pass without checking the result you care about. A discount test that only checks the return type still passes when the discount disappears.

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

Reload Claude Code plugins with `/reload-plugins` or start a new Codex session.

Also available for **Cursor, Antigravity, OpenCode, Gemini CLI, Devin CLI, Kimi Code, Hermes Agent, Muse, Pi, Factory Droid, GitHub Copilot CLI, and Qwen Code**. See the [installation guide](docs/install.md) for each tool and for single-skill setup.

## Pick your starting point

| You want | Type | You get |
| --- | --- | --- |
| Finish one task | `/proveit:goalrun` | Checks for the task |
| Start a new project | `/proveit:goalrun-harness` | A workflow for your stack |
| Set up an existing project | `/proveit:goalrun-harness` | A workflow that reuses your tools and rules |

In Codex, replace `/proveit:` with `$`.

### Finish one task

Get runnable checks tied to requirement IDs without setting up a project harness. Paste this example into your agent chat.

```text
/proveit:goalrun Add CSV export to the orders page
```

Before calling the task done, [Goalrun](.agents/skills/goalrun/SKILL.md) checks whether the tests catch deliberate defects. It edits your working files in place and restores their original contents after each break.

## Make every task in your repo prove itself

Get the same checks-and-review workflow across tasks, agents, and sessions. Goalrun sets the standard for one task. [Goalrun Harness](.agents/skills/goalrun-harness/SKILL.md) writes that workflow into the project once, so you can ask for features without restating the steps.

### Start a new project

Get project rules, lifecycle skills, and a feature spec template from the start. Tell the agent which stack to use.

```text
/proveit:goalrun-harness Set up a new Python project with unittest
```

### Set up an existing project

Keep the rules, skills, test commands, and CI you already use. The agent reads them, binds equivalent rules and skills, reuses test, build, and lint commands, and adds what the workflow still needs.

```text
/proveit:goalrun-harness Set up the harness for this project
```

### The next day

Ask for a feature in plain language. For example, type **Add password reset**. The agent follows the project's workflow.

1. Write the acceptance criteria in a spec with requirement IDs.
2. Write a runnable test for each requirement and check that it fails for the expected reason.
3. Implement password reset and rerun the affected tests.
4. Run the project gates and verify that the tests catch controlled defects.
5. Review the verified diff.

<details>
<summary>Files added by default on GitHub</summary>

- **Project rules and lifecycle skills**
  `.agents/rules/` and `.agents/skills/`
- **Workflow, check profile, generated index, and verification tools**
  `.harness/workflow.md`, `.harness/profile.json`, `.harness/index.json`, `.harness/tools/`, `.harness/verify.sh`, and `scripts/harness`
- **Feature spec template**
  `docs/specs/_template.md`
- **Issue and PR templates, CI checks, and a local pre-push hook**
  `.github/ISSUE_TEMPLATE/feature.yml`, `.github/PULL_REQUEST_TEMPLATE.md`, `.github/workflows/description.yml` / `.github/workflows/harness.yml`, and `.githooks/pre-push`

</details>

When a project already has its own harness, or 20 or more rules and skills, Proveit uses `.harness/proveit/` for its profile, tools and workflow guide. Run `./.harness/proveit/harness status` to check readiness. The project keeps its own rules, specs, CI, hooks and templates.

Setup is complete once the agent connects the project's commands and checks that the workflow works. If you start with no tests, you still need runnable checks to verify a feature. Goalrun runs on macOS and Linux. It does not run directly on Windows.

## A real Goalrun run

The discount test first checks only the return type. Goalrun disables the discount, the test still passes, and Goalrun reports **HOLLOW**. After the test checks the exact discounted price, it catches the same defect and earns **VERIFIED**.

<p align="center">
  <img src="docs/media/terminal.png" width="800" alt="Goalrun output showing HOLLOW followed by VERIFIED">
</p>

<details>
<summary>Open the HTML report</summary>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/report-en-dark.png">
    <img src="docs/media/report-en-light.png" width="800" alt="Goalrun HTML report for the discount demo">
  </picture>
</p>

</details>

Goalrun can hand off a named run and its checkpoint to another agent. Its HTML report shows verdicts and changes between runs, and can link screenshots and logs to checks. Reports ship with English and Vietnamese labels and accept translation files for other languages.

## Other skills

| Skill | What it does |
| --- | --- |
| [`normalize`](.agents/skills/normalize/SKILL.md) | Turns a loose request into an engineering prompt with clear completion and escalation criteria. |
| [`testcase`](.agents/skills/testcase/SKILL.md) | Derives and reviews test cases from specs or approved Figma designs, then implements automatable cases. |
| [`docs-review`](.agents/skills/docs-review/SKILL.md) | Audits docs against a spec and cites the lines behind each verdict. |
| [`playwright-cdp`](.agents/skills/playwright-cdp/SKILL.md) | Captures Notion pages and Slack threads, including comments and attachments, as Markdown through a logged-in browser. |

## Documentation

[Installation guide](docs/install.md) · [Architecture](docs/how-it-works.md) · [Runs, handoff and reports](docs/runs-and-reports.md) · [Contributing](docs/contributing.md) · [License](LICENSE)
