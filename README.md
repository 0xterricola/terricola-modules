# Terricola Modules

Independent [Logos Basecamp](https://docs.logos.co/basecamp/install-logos-basecamp)
module catalog maintained by Terricola. Signed packages for macOS (Apple
silicon) and Linux (x86-64).

## Install

Add the following URL in Basecamp **Settings → Package Repositories**:

```text
https://terricola.wei.limo/logos-catalog.json
```

Then open Package Manager and install the app you want. Basecamp resolves
the required core modules. Verify the package signer before trusting it.

[Direct GitHub descriptor](https://raw.githubusercontent.com/0xterricola/terricola-modules/refs/heads/main/logos-repo.json)
· [Live package index](https://github.com/0xterricola/terricola-modules/releases/download/index/index.json)
· [Field Wallet user guide](https://github.com/0xterricola/field-wallet/blob/main/docs/GETTING_STARTED.md)

The human-readable `terricola.wei` name uses [Wei Name Service (WNS)](https://github.com/z0r0z/wei-names), an alternative Ethereum namespace. The gateway resolves its content reference to an IPFS-hosted catalog descriptor.
The index and downloadable LGX assets are currently hosted on GitHub.
Use either descriptor URL, not both.

## Available applications

| App | Description | Signed releases |
| --- | --- | --- |
| [Field Wallet](https://github.com/0xterricola/field-wallet) | Self-custodial LEZ testnet wallet and provider SDK | [Core](https://github.com/0xterricola/terricola-modules/releases/tag/field_wallet-v0.2.0) · [UI](https://github.com/0xterricola/terricola-modules/releases/tag/field_wallet_ui-v0.2.0) |
| [Testimonial](https://github.com/0xterricola/field-wallet/tree/main/sdk/cpp/examples/testimonial-demo) | Independent reference app using Field's SDK to publish a testnet testimonial | [Core](https://github.com/0xterricola/terricola-modules/releases/tag/testimonial-v0.2.0) · [UI](https://github.com/0xterricola/terricola-modules/releases/tag/testimonial_ui-v0.2.0) |

All four v0.2.0 packages were published on December 30, 2026; each contains
both supported platform variants. Expected signer fingerprint:
`4E01 A993 CC37 B601`. The public DID in [logos-repo.json](logos-repo.json)
is the authoritative expected identity. The package publisher display label
may be a generated identifier on older Basecamp versions.

## Maintainers

[Catalog release guide](CATALOG.md) · [Frozen Field source](https://github.com/0xterricola/field-wallet/tree/9d05c3139cb1731c495afa55bf9bd60a797c811a)
· [Release-action improvement](https://github.com/logos-co/logos-modules-release-action/pull/38)

Do not replace a published module version or change its recorded source
binding to update documentation. New releases use the reviewed protected
two-platform workflow. The license inventory is linked at the frozen Field
source revision; package signatures do not independently establish source
rights or runtime trust.

[Report catalog packaging issues](https://github.com/0xterricola/terricola-modules/issues)
· [Report Field Wallet issues](https://github.com/0xterricola/field-wallet/issues)
