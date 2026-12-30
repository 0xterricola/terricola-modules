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

## Release

Use **Field release (official action)** on main. Select one module and run it.
Submit the four modules independently. No build-only sets, no local package
import, no third build. Both darwin-arm64 and linux-amd64 are required in each run.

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

Once every module passes, check the rolling index, then install ordinary
packages from the catalog. A green Linux build alone is not a release.
