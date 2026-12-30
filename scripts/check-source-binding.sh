#!/usr/bin/env bash
# Verify the exact frozen submodule, catalog versions and trusted signer.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
python3 scripts/check-release-variants.py
python3 - "${1:-}" <<'PY'
import hashlib, json, os, pathlib, re, subprocess, sys
def git(*a, cwd="."):
    return subprocess.check_output(("git",) + a, cwd=cwd, text=True).strip()
def fail(m): sys.exit("STOP (source binding): " + m)
b = json.load(open("field-release.json"))
sub = b["submodule"]
for k in ("sourceRevision", "sourceTree"):
    if not re.fullmatch(r"[0-9a-f]{40}", b[k]): fail(k + " is not a full commit/tree id")
pinned = git("ls-files", "--stage", "--", sub).split()   # the index: staged at init, committed in CI
if len(pinned) < 2 or pinned[0] != "160000" or pinned[1] != b["sourceRevision"]:
    fail("the recorded submodule pointer is not the bound source revision")
if git("rev-parse", "HEAD", cwd=sub) != b["sourceRevision"]: fail("the submodule checkout is not the bound revision")
if git("rev-parse", "HEAD^{tree}", cwd=sub) != b["sourceTree"]: fail("the submodule tree is not the bound tree")
if git("status", "--porcelain", "--untracked-files=all", cwd=sub): fail("the submodule checkout has local changes")

names = set()
for m in b["catalogued"]:
    if not m["path"].startswith(sub + "/"): fail(m["path"] + " is outside " + sub)
    meta = json.load(open(m["path"] + "/metadata.json"))
    if meta["name"] != m["name"] or meta["version"] != m["version"]:
        fail("%s: metadata.json says %s %s, field-release.json says %s %s"
             % (m["path"], meta["name"], meta["version"], m["name"], m["version"]))
    names.add(m["name"])
if names != {"field_wallet", "field_wallet_ui", "testimonial", "testimonial_ui"}:
    fail("catalogued modules must be field_wallet, field_wallet_ui, testimonial, testimonial_ui")

did = b["expectedSignerDid"]
if not re.fullmatch(r"did:jwk:[A-Za-z0-9_-]+", did): fail("expectedSignerDid must be a public did:jwk")
repo = json.load(open("logos-repo.json"))
if repo.get("trustedSigners") != [{"name": "Field Wallet Release", "did": did}]:
    fail("logos-repo.json must trust exactly {Field Wallet Release, expectedSignerDid}")

# The canonical catalog repository (no redirects).
crepo = b.get("catalogRepository", "")
if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", crepo): fail("field-release.json catalogRepository must be <owner>/<repo>")
if repo.get("homepage") != "https://github.com/" + crepo:
    fail("logos-repo.json homepage must be https://github.com/" + crepo)
if repo.get("indexUrl") != "https://github.com/%s/releases/download/index/index.json" % crepo:
    fail("logos-repo.json indexUrl must be the index release of " + crepo)
running = os.environ.get("GITHUB_REPOSITORY")
if running is not None and running != crepo:
    fail("running in %s, not the canonical catalog repository %s" % (running, crepo))

print("source binding OK: %s; %s (tree %s); %s; signer %s…" %
      (crepo, b["sourceRevision"][:12], b["sourceTree"][:12],
       ", ".join("%s %s" % (m["name"], m["version"]) for m in b["catalogued"]), did[:16]))
PY
