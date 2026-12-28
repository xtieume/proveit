---
id: F-0002
title: "Introduce the project in three languages and keep reference guides in docs"
revision: 3
issue: null
allowed_paths:
  - README.md
  - README.vi.md
  - README.ja.md
  - docs/install.md
  - docs/contributing.md
  - docs/runs-and-reports.md
  - docs/media/**
  - .harness/features/F-0002/**
  - docs/specs/F-0002/**
required_checks: []
dependencies: []
risk: low
---

## Overview

The README explains the problem, leads with installation and shows when to use Goalrun on its own or set up Goalrun Harness for a new or existing project. It describes the generated files and the remaining integration checks, then shows a real hollow test. Installation, contribution and run guides live in `docs/`.

## Requirements

| REQ | Requirement | Dimension | Source | Quote |
| --- | --- | --- | --- | --- |
| REQ-0002-01 | Offer the README in English, Vietnamese and Japanese, each linking to the other two. | Content | README.md | README.ja.md |
| REQ-0002-02 | Resolve every relative link in the README files and the three guides. | Integration | README.md | docs/install.md |

## Test cases

| ID | REQ | Type | Case | Preconditions | Steps | Expected | Distinguishes | Priority | Automation | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-0002-01 | REQ-0002-01 | Positive | Switch language | Repository page | Open each README and follow its language links | The other two versions open | A missing translation link | P2 | N | Review of the three files |
| TC-0002-02 | REQ-0002-02 | Negative | Broken link | Checkout | Resolve every relative link from its own file | No missing target | Paths left over from the old README | P1 | N | Pull request verification section |

## Case review

Documentation only. No runtime behavior changes, so required_checks stays empty.

## Out of scope

External link availability and native review of the translations.
