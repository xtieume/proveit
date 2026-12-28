---
id: F-0001
title: "Bootstrap portable project checks and verify bounded behavior"
revision: 1
issue: null
allowed_paths:
  - .agents/skills/goalrun/**
  - .agents/skills/goalrun-harness/**
  - .agents/skills/testcase/**
  - .agents/skills/docs-review/**
  - .github/**
  - .gitlab/**
  - .muse-plugin/plugin.json
  - .harness/features/F-0001/**
  - docs/specs/F-0001/**
  - docs/examples/booking/**
  - docs/examples/stock/**
  - tests/**
  - templates/proveit
  - AGENTS.md
  - README.md
  - README.vi.md
required_checks: []
dependencies: []
risk: high
---

## Overview

[PR 43](https://github.com/xtieume/proveit/pull/43) connects ordinary specifications to repeatable project checks. A project owns its commands and verifier. A versioned specification defines behavior and acceptance IDs. The corresponding feature record links that specification to the files and checks it affects.

## Requirements

| REQ | Requirement | Dimension | Source | Quote |
| --- | --- | --- | --- | --- |
| REQ-0001-01 | Discover checks on new and maintained projects without replacing manual commands. | State | .agents/skills/goalrun-harness/SKILL.md | Keep manual commands in the project profile. |
| REQ-0001-02 | Maintain one feature record per folder specification and reject invalid links, revisions and dependencies. | State | .agents/skills/goalrun-harness/SKILL.md | One feature per folder |
| REQ-0001-03 | Local and CI stages select commands from the profile and fail before execution on invalid references. | Integration | .agents/skills/goalrun-harness/scripts/gates.py | --plan |
| REQ-0001-04 | Keep project verification replaceable and reject empty or mismatched test results. | Integration | .agents/skills/goalrun-harness/SKILL.md | Require positive execution counts |
| REQ-0001-05 | Require all fifteen populated sections for GitHub and GitLab change descriptions. | Input | .github/PULL_REQUEST_TEMPLATE.md | Fill every section with visible content. |
| REQ-0001-06 | Refuse completion without current full verification and required finite coverage. Distinguish lost evidence from observed regressions. | State | .agents/skills/goalrun/SKILL.md | proof_stale: false |
| REQ-0001-07 | Ship the new skill and its portable helpers with synchronized host metadata. | Integration | AGENTS.md | python3 scripts/sync_plugins.py |

## Test cases

| ID | REQ | Type | Case | Preconditions | Steps | Expected | Distinguishes | Priority | Automation | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-0001-01 | REQ-0001-01 | Boundary | Add a module | Empty checkout | Initialize, add Go, override its command and add Python | Python discovered and override preserved | Replacing project settings | P1 | Y | scripts/test_harness.py |
| TC-0001-02 | REQ-0001-02 | Negative | Invalid registry | Two features | Add cyclic links or edit acceptance without a spec change | Reject before writing | Duplicate authority | P1 | Y | scripts/test_harness.py |
| TC-0001-03 | REQ-0001-03 | Negative | Invalid stage | Valid check followed by missing check | Request stage execution | No command starts | Partial execution | P0 | Y | tests/test_gates.py |
| TC-0001-04 | REQ-0001-04 | Negative | Wrong selector | Go test module | Select another name | Reject even with successful process | Exit status alone | P0 | Y | tests/test_case_runner.py |
| TC-0001-05 | REQ-0001-05 | Negative | Omit a section | Complete submission | Remove each heading in turn | Reject every omission | Checking count alone | P1 | Y | tests/test_description.py |
| TC-0001-06 | REQ-0001-06 | Boundary | Late payment | Last room | Retry twice, expire, transfer hold and deliver late capture | Detect double charge despite correct hold ownership | Shortest path only | P0 | Y | docs/examples/booking/run_sample.py |
| TC-0001-07 | REQ-0001-07 | Positive | Host catalogs | Synced manifests | Run plugin tests and metadata comparison | Skill discoverable without release version edits | Missing host entry | P1 | Y | tests/test_plugins.py |

## Case review

Run the harness tests under .agents/skills/goalrun-harness/scripts and the named repository tests above. Supplement them with tests/test_harness_flow.py for whole-run verification, tests/test_project_template.py for adapter replacement, tests/test_platforms.py for local push rejection, and the engine's test_run_contract.py and test_run_diagnose.py for missing obligations and previously caught breaks. This repository has no root profile, so required_checks stays empty. The workflow in .github/workflows/test.yml names the actual checks. Evidence belongs to each run and commit.

## Out of scope

No production rollout, guaranteed coverage beyond declared bounds or automatic resolution of ambiguous business policy. Browser and real PostgreSQL exercises have separate prerequisites. A successful deterministic example does not establish that an independent agent resolved every specification question.
