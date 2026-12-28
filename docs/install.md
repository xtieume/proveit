# Install proveit

proveit packages the same skill catalog for plugin marketplaces, extension managers, and native skill directories. Choose one installation method per host so the same skills are not loaded twice.

## Plugin marketplaces

### Claude Code

```bash
claude plugin marketplace add xtieume/proveit
claude plugin install proveit@proveit-marketplace
```

### ZCode

Reads `.zcode-plugin/`:

```bash
zcode plugin marketplace add xtieume/proveit
zcode plugin install proveit@proveit-marketplace
```

### Codex app / CLI

```bash
codex plugin marketplace add xtieume/proveit
codex plugin add proveit@proveit-marketplace
```

For a local checkout, use `codex plugin marketplace add ./proveit` instead. In the Codex app, select the `proveit` marketplace in Plugins and restart the session.

See [Codex setup](../.codex/INSTALL.md) for older CLI versions, Windows, and updates. This repository marketplace is separate from OpenAI's public directory.

### Other plugin hosts

All hosts below use the same skill catalog:

| Host | Install | Packaging |
| ---- | ------- | --------- |
| Cursor | Add the GitHub repository URL in Settings -> Plugins when supported, or use [native skills](#native-skills-cursor--antigravity--opencode) below | `.cursor-plugin/plugin.json` |
| Devin CLI | `devin plugins install xtieume/proveit` | `.devin-plugin/plugin.json` + root `skills/` |
| Kimi Code | `/plugins install https://github.com/xtieume/proveit` | `.kimi-plugin/plugin.json` |
| Hermes Agent | `hermes plugins install xtieume/proveit --enable` | `.hermes-plugin/` registers each skill |
| Muse | Clone the repo, then `muse plugins install ./proveit` | `.muse-plugin/` lists each skill explicitly |
| Gemini CLI | `gemini extensions install https://github.com/xtieume/proveit` | `gemini-extension.json` + root `skills/` |
| Pi | `pi install git:github.com/xtieume/proveit` | `package.json` -> `pi.skills` |
| Factory Droid | `droid plugin marketplace add https://github.com/xtieume/proveit`, then `droid plugin install proveit@proveit-marketplace` | Claude-compatible marketplace |
| GitHub Copilot CLI | `copilot plugin marketplace add xtieume/proveit`, then `copilot plugin install proveit@proveit-marketplace` | Claude-compatible marketplace |
| Qwen Code | `qwen extensions install xtieume/proveit` | Claude-compatible marketplace |

Install from a local checkout where the host supports local paths when testing unpublished changes. Restart active sessions after installation.

Native skill loading follows each host's capabilities: workflows requesting independent subagents need a host with delegation tools. Packaging follows [Superpowers' host adapters](https://github.com/obra/superpowers).

## Native skills (Cursor / Antigravity / OpenCode)

Clone the repository to a permanent location, then link each skill into the target project:

```bash
git clone https://github.com/xtieume/proveit.git /absolute/path/to/proveit
mkdir -p .agents/skills
for skill in /absolute/path/to/proveit/.agents/skills/*; do
  ln -s "$skill" .agents/skills/
done
```

Existing entries are preserved; `ln -s` reports same-name collisions.

For global installation, create the host's skill directory and link or copy each skill into it:

| Host | Global skill directory |
| ---- | ---------------------- |
| Codex | `~/.agents/skills/` |
| Cursor | `~/.cursor/skills/` |
| Antigravity | `~/.gemini/antigravity/skills/` |
| OpenCode | `~/.config/opencode/skills/` |
| Claude Code | `~/.claude/skills/` |

See [OpenCode setup](../.opencode/INSTALL.md) for complete commands. On Windows, copy folders instead of symlinking. Install once per host and avoid loading the same catalog through both a plugin and native skill links.

## Installing a single skill

Copy `.agents/skills/<name>/` into the target host's skill directory.

Include `goalrun/` alongside `docs-review/` or `testcase/` — both rely on `goalrun`'s persistent run context.

Skills trigger on natural language. Explicit invocation is host-specific: `$testcase` on Codex, `/<name>` where supported, or OpenCode's `skill` tool.

## Optional setup for browser capture

Only `playwright-cdp` requires dependencies beyond Python 3 stdlib:

```bash
cd .agents/skills/playwright-cdp/scripts && npm install   # once
```
