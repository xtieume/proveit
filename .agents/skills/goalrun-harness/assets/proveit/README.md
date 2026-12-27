# Project starter

Use a new directory. Copy this tree including dotfiles. In an existing repository compare files before adopting individual parts, especially project rules, workflows and hooks.

## First setup

Use a POSIX shell and Python 3. Point to the trusted installed skill directory containing `scripts/harness.py`. From the new project root:

```sh
HARNESS_HOME=/path/to/installed-skill ./scripts/harness init
./scripts/harness check
./scripts/harness feature --title "Reserve a seat"
```

Initialization saves the Python helper under `.harness/tools/` for offline use. Commit the helper, its bundled license, the generated `.harness/index.json`, specs and scripts. Review upstream helper updates explicitly before replacing that file. Keep the project license separate.

The first feature in an empty project uses `docs/specs/F-0001/spec.md`. Add the requirements and cases there before implementation. See [AGENTS.md](AGENTS.md) for review and verification.

## Maintenance

After changing manifests or project tooling, run `./scripts/harness sync`, review the diff and run `./scripts/harness check`. The GitHub workflow checks configuration on pushes and pull requests. Add project-specific build and test jobs separately. A successful configuration check alone does not establish feature correctness.

To enable local checks in an ordinary clone, run the following once. It leaves existing hook configurations and existing pre-push files alone. With custom hooks, integrate `./scripts/harness check` into your own hook instead.

```sh
if ! git config --get core.hooksPath >/dev/null; then
  hook=$(git rev-parse --git-path hooks/pre-push) &&
    test ! -L "$hook" && test ! -e "$hook" &&
    mkdir -p "$(dirname "$hook")" && cp -n .githooks/pre-push "$hook"
fi
```

## Verification

Run `./scripts/harness verify` after preparing the project verifier.
The project owns `.harness/verify.sh`. Replace it to change tools. It runs at
the repository root after configuration checks. Return zero only for current,
complete evidence. Fail on missing tests, skipped required cases and errors.
Keep credentials outside version control. Configuration lint never runs the verifier.
