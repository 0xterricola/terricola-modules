# Field Wallet catalog

This catalog publishes four modules from the exact signed Field Wallet source
revision and tree recorded in `field-release.json` and checked by
`scripts/check-source-binding.sh`.

| Module | Version |
| --- | --- |
| field_wallet | 0.2.0 |
| field_wallet_ui | 0.2.0 |
| testimonial | 0.2.0 |
| testimonial_ui | 0.2.0 |

All four listed v0.2.0 packages have been published and verified. The
existing release tags are immutable with respect to their source/configuration
binding. A README change does not authorize another release.

## Release

For a subsequent release, first review which module actually changed and its
dependency compatibility. Preserve unchanged packages and their original
source binding. Mixed-version historical-binding checks must be qualified
before new source or version bindings are activated.

Use **Field release (official action)** on main. Select one module and run it.
Dispatch only the module versions intentionally being released, independently.
No redundant build-only sets, local package import or additional build. Both darwin-arm64 and linux-amd64 are required in each run.

The pinned reviewed fork of the official Logos release action adds an opt-in
strict-platform check, protected publish environment and expected signer check.
Failed, cancelled or missing builds do not enter the publish job. Verify the two
variants, merge, sign inline with the dedicated package JWK, verify the complete
manifest and expected DID, publish, then rebuild the catalog index. The
post-check verifies actual published bytes, signature, version, tag source and
sidecar; a package missing a platform never counts as complete.

The four module queues are independent. Re-dispatch a failed module only.
Already-complete releases are verified and skipped, not replaced. Do not force
replace, unpublish or change a version to work around runner allocation.
Re-run failed jobs only if the same pinned workflow run retains both verified
artifacts; if unavailable, use a fresh run of the failed module.

## Signing setup

Create the **signing_key** secret in the protected GitHub environment
`field-catalog-publish` in this catalog repository. Use only the existing
dedicated LGX release Ed25519 private JWK corresponding to the trusted public
DID in `logos-repo.json`. Do not use a wallet or GitHub authentication key.
Keep the environment restricted to main; retain the configured approval
protection. The reusable action reads that environment secret only in its
publish job. No key in source, logs, commands, or artifacts, and do not add
a duplicate repository-level secret.

The official index and unpublish action pins are unchanged. The upstream
strict-release contribution is separate from Field Wallet runtime. The action
does not import Codemagic artifacts; alternative infrastructure requires a
separate reviewed path.

After the selected modules pass, verify the rolling index and install the
ordinary packages from the catalog. A green Linux build alone is not a release.
The existing v0.2.0 publication does not need to be rerun.
