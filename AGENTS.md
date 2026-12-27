# AGENTS.md

## Overview

proveit: agent skills for the requirement-to-ship pipeline, packaged for many agent hosts.
Nothing is done until a check proves it. The plugin is `proveit`; `testcase` is one of its skills.

- `goalrun-harness`: project setup, feature specs and provider lint
- `testcase`: requirement → test cases → runnable tests
- `goalrun`: build until a ledger of checks proves done (the engine the others call)
- `docs-review`: audit docs against a spec
- `normalize`: rewrite a loose prompt into an engineering prompt
- `playwright-cdp`: pull Notion/Slack pages into markdown

## Layout

- `.agents/skills/<name>/`: `SKILL.md`, `references/`, `scripts/` (`skills/` is a symlink to it)
- `.*-plugin/`, `package.json`, `gemini-extension.json`: host manifests
- `README.md`, `docs/how-it-works.md`: English, each with a `.vi.md` twin
- `scripts/`: repo tools · `tests/`: packaging tests

## Build and test

- Python tooling: Python 3, stdlib only, no install step. `playwright-cdp` is the exception: Node + `playwright-core`.
- Run what CI runs: `.github/workflows/test.yml`.
- Added or renamed a skill → `python3 scripts/sync_plugins.py`.

## Making changes

1. Branch from `main`. Never push to `main`.
2. Change code → add a test that fails before the change.
3. Change `.agents/skills/goalrun/SKILL.md` → re-run `.agents/skills/goalrun/references/pressure-test.md` and update it.
4. Change a `goalrun` command or flag → update `.agents/skills/testcase/SKILL.md` and `.agents/skills/docs-review/SKILL.md`.
5. Change `README.md` or `docs/how-it-works.md` → update its `.vi.md` twin.
6. PR title in Conventional Commits (`fix`, `feat`, `!` for breaking). Release bumps the version from it; never edit versions by hand.

## Review

1. Run main's copy, never the PR's, isolated from the checkout's modules: `git show origin/main:scripts/review_skills.py | python3 -I - --base origin/main` (`--fix` if you will edit skills). No output means `main` has no copy: pick by hand (below).
2. Read each `SKILL.md` it prints. Follow it.
3. Apply each `note` line.

Cannot run it, or `main` has no copy yet? Pick by hand from
[sanyuan-skills](https://github.com/sanyuan0704/sanyuan-skills) at `SKILLS_SHA` in `.github/workflows/review.yml` on `main` (never the PR's copy):

- Any change → `code-review-expert`
- File in `.agents/skills/` outside `scripts/` changed → also `skill-review`
- You edit that file → also `skill-forge`

## Code Review Rules

- goalrun (engine or `SKILL.md`) reaches VERIFIED or DONE without a break that made a real test fail → flag it.
  PASS needs only exit 0 with a test run; MANUAL needs a current signature. Safe: a test that fails before the change.
- `ledger.tsv`, `signoff.tsv`, `verify-waivers.json` or run store renamed/reordered → flag it.
  Safe: append new columns or keys.
- A step in "Making changes" skipped → flag it.

## Skill evaluation

Before claiming improvement, run `python3 tests/eval_skills.py origin/main HEAD --output /tmp/eval.json`
on committed code in an isolated environment. CI compares against the PR base or previous push.
Read both commit IDs and each paired outcome in the skill-eval artifact. Retain previous
probes and add a failing example for each behavior change. A missing check or failing
candidate blocks the change. Added coverage and unchanged results do not prove improvement.

The automated checks exercise selected Goalrun report cases, the booking fault when supported,
harness scenarios from both revisions, local self-checks, rendering and skill metadata.
Inspect the failure reason before crediting a gain. Different suite versions can overlap.
For instruction changes, also compare fresh sessions on the same frozen projects, prompts,
model and tool permissions. Record first attempts, missed requirements and detected faults.
Never infer agent quality from metadata or self-checks alone.

### Independent instruction trial for goalrun-harness

Run from the repo root on trusted commits in a disposable environment.
Use a new directory for every pair. Run
`python3 tests/agent_eval.py /tmp/new-pair --prepare BASE HEAD`
with actual revisions. This holds the candidate engine constant and varies only SKILL.md.
Assign each printed line to a separate fresh subagent with no inherited history.
Use the same model, effort and permissions. Give only that project, that skill
and the printed request. Restrict writes to the assigned project, disable network,
prohibit delegation and hide sibling directories, controller files and rubrics.
Wait for both to finish. Do not fix their outputs. Run
`python3 tests/agent_eval.py /tmp/new-pair` once. Preserve result.json and
both session reports. Record model, revision pair and environment. Examine every
loss and any failed candidate check before accepting. Repeat with new pairs
before attributing a difference to the instructions. This is a controller task,
not a substitute for CI or a claim that CI can launch an agent.

### Local evaluation before push

In each trusted Proveit worktree run `python3 tests/pre_eval.py --install` once.
Keep existing custom hooks and chain the controller with the same Git input if present.
Push a clean topic HEAD with feature trailers and a local origin/main reference.
The local hook runs the regression suites, packaging, feature coverage, and paired
revision checks without a CI service. Changes to goalrun-harness or the trial controller
also launch two fresh Codex CLI sessions (requires Codex login and model access).
The first installation with no earlier skill runs two candidate smoke trials.
Inspect the printed temporary directory for comparison.json, test logs and trial/result.json.
Missing prerequisites or failed checks block the push. Real PR text, cloud reviewers and
other operating systems still require their respective environments.
