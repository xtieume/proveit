# Project workflow

1. Run `./scripts/harness check` at the start. For a missing tool, follow README setup. If manifests changed, run `./scripts/harness sync`, inspect the diff, and recheck. Preserve local rules, custom commands and existing hooks.
2. Find the matching feature in `docs/specs/`. For a new behavior, use `./scripts/harness feature --title "Short title"`. Keep existing IDs, increment the revision for changes to requirements and list affected consumers. Keep diagrams and rules beside the spec.
3. Map requirements to concrete cases. Record the input, observable result, and a counterexample for each case. Run each relevant tool from its module directory. Record missing dependencies, zero matches, skipped cases and remaining decisions.
4. Run the project verifier through `./scripts/harness verify` to check the feature and dependent cases at the current revision. Run a controlled break and restore it in isolation. Require current evidence for every required check before claiming completion. Never change expected results just to pass.
5. Recheck configuration before handing off. Include commands, observed counts, evidence, unverified cases and rollback notes in the change request. Keep secrets and raw local runs private.
