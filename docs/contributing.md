# Contributing and repository layout

## House rules

Every skill in this repository follows four conventions so new skills remain predictable:

- **`SKILL.md` stays small.** Detailed reference material lives in `references/` and loads only when the task needs it.
- **Review before returning.** Deliverable-producing skills finish with an independent subagent pass that re-derives and attacks the output until a round adds nothing new.
- **Scripts use stdlib.** Python 3 or Node with no install step unless the skill documents one (currently only `playwright-cdp`). Scripts lint output instead of trusting it.
- **Verdicts carry evidence.** Every claim about a document or requirement cites its source line.

## Adding a skill

1. Create `.agents/skills/<name>/SKILL.md` with frontmatter `name` and `description` (starting with `Use when`), plus optional `references/` and `scripts/`.
2. Directory-based hosts discover the skill automatically. Muse requires an explicit skill list: run `python3 scripts/sync_plugins.py` after adding or removing a skill (CI checks for drift with `--check`).
3. Add the new skill to the skills table in `README.md`, `README.vi.md`, and `README.ja.md`.

Do not edit manifest versions by hand. Merging to `main` runs release automation using Conventional Commits titles (`feat:` bumps minor, `!` or `BREAKING CHANGE` bumps major, everything else bumps patch), synchronizing all plugin, marketplace, Gemini, Pi, and Hermes manifests, tagging the commit, and publishing a release.

## Repository layout

```
.agents/skills/<name>/     SKILL.md + references/ + scripts/
.claude-plugin/            Claude Code manifests
.zcode-plugin/             ZCode manifests
.codex-plugin/             Codex plugin metadata
.agents/plugins/           Codex repository marketplace
.cursor-plugin/            Cursor plugin metadata
.devin-plugin/             Devin plugin metadata
.kimi-plugin/              Kimi plugin metadata
.hermes-plugin/            Hermes manifest + native skill registration
.muse-plugin/              Muse manifest + marketplace
.codex/INSTALL.md          Codex installation guide
.opencode/INSTALL.md       OpenCode native skill installation guide
skills -> .agents/skills   Shared catalog for convention-based hosts
gemini-extension.json      Gemini CLI extension metadata
package.json               Pi package metadata
scripts/sync_plugins.py    Release versions + Muse skill catalog
docs/                      Architecture diagrams, install guide, runs/reports, examples
```
