#!/usr/bin/env bash
# Fail if this catalog has any way to publish other than the official release
# action, with explicitly reviewed strict-platform fork, protected inline signing.
#   scripts/check-release-routes.sh
# Stdlib-only (no YAML parser needed), so it runs the same on a runner and locally.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
python3 scripts/check-release-variants.py
python3 - <<'PY'
import json, pathlib, re, subprocess, sys

def fail(m): sys.exit("STOP (release routes): " + m)

b = json.load(open("field-release.json"))
action_sha = b["officialAction"]["sha"]
release_repo = b["releaseAction"]["repository"]
release_sha = b["releaseAction"]["sha"]
# The reviewed maintenance action only regenerates the catalog index. Keep
# this pin separate from field-release.json, the frozen release provenance.
index_repo = "0xterricola"
index_sha = "bb6394a7e23387b8e1ca274925516bedd1c90014"
if release_repo != "0xterricola/logos-modules-release-action": fail("unexpected strict action fork")
if release_sha == "0" * 40: fail("strict action must be bound to the signed public fork commit before release")
if b.get("publisherMetadata") != {"name": "Terricola", "url": "https://terricola.wei.limo"}:
    fail("unexpected publisher display metadata")
tool_sha = b["releaseTool"]["sha"]
hex40 = re.compile(r"^[0-9a-f]{40}$")
if not (hex40.match(action_sha) and hex40.match(tool_sha) and hex40.match(release_sha) and hex40.match(index_sha)):
    fail("officialAction.sha / releaseTool.sha must be full commit ids")

wf_dir = pathlib.Path(".github/workflows")
allowed = {"release-field.yml", "rebuild-index.yml", "unpublish.yml", "validate-repo.yml"}
present = {p.name for p in wf_dir.iterdir() if p.is_file()}
extra = present - allowed
if extra:
    fail("unexpected workflow file(s): %s (only %s)" % (", ".join(sorted(extra)), ", ".join(sorted(allowed))))
missing = allowed - present
if missing:
    fail("missing workflow file(s): " + ", ".join(sorted(missing)))
for gone in ("scripts/add-module.sh", "scripts/catalog.sh", "includes.json"):
    if pathlib.Path(gone).exists():
        fail(gone + " belongs to the base's per-module release path; it is removed in the Field catalog")

# Anything that could create releases, upload assets or move tags by hand.
manual = re.compile(
    r"gh\s+release\s+(create|upload|edit)|action-gh-release|upload-release-asset|"
    r"/releases/\S*assets|uploads\.github\.com|git\s+push|git\s+tag\s|"
    r"repos/[^ ]+/releases['\"]?\s*(-X|--method)?\s*POST|createRelease")
uses_re = re.compile(r"^\s*(?:-\s*)?uses:\s*([^\s#]+)", re.M)
action_re = re.compile(r"^(logos-co|0xterricola)/logos-modules-release-action/\.github/workflows/([a-z-]+\.yml)@(.+)$")
secret_re = re.compile(r"secrets\.([A-Za-z0-9_]+)")

calls = {}
for p in sorted(wf_dir.glob("*.yml")):
    text = p.read_text()
    if manual.search(text):
        fail("%s contains a manual release/upload/tag/push command" % p)
    for ref in uses_re.findall(text):
        if ref.startswith("./"):
            fail("%s calls a local reusable workflow (%s); call the official action directly" % (p, ref))
        m = action_re.match(ref)
        if m:
            owner, workflow, sha = m.groups()
            if workflow == "release.yml":
                wanted = ("0xterricola", release_sha)
            elif workflow == "rebuild-index.yml":
                wanted = (index_repo, index_sha)
            elif workflow == "unpublish.yml":
                wanted = ("logos-co", action_sha)
            else:
                fail("unexpected release-action workflow " + workflow)
            if (owner, sha) != wanted:
                fail("%s uses an unreviewed action: %s" % (p, ref))
            calls.setdefault(workflow, []).append(p.name)
            continue
        if ref.startswith(("logos-co/logos-modules-release-action", "0xterricola/logos-modules-release-action")):
            fail("%s references the release action in an unexpected way: %s" % (p, ref))
        repo, _, pin = ref.partition("@")
        if not hex40.match(pin):
            fail("%s: %s is not pinned to a full commit" % (p, ref))
    for s in secret_re.findall(text):
        if s != "GITHUB_TOKEN" and not (p.name == "release-field.yml" and s == "signing_key"):
            fail("%s reads unexpected secrets.%s" % (p, s))
    if re.search(r"^\s*secrets:\s*inherit", text, re.M):
        fail("%s passes secrets: inherit" % p)
    if "logos-modules-release-tool" in text and tool_sha not in text:
        fail("%s checks out the release tool at another ref" % p)

if calls.get("release.yml") != ["release-field.yml"]:
    fail("release.yml must be called exactly once, from release-field.yml (found %s)" % calls.get("release.yml"))
for wf in ("rebuild-index.yml", "unpublish.yml"):
    if calls.get(wf) != [wf]:
        fail("%s must be called exactly once, from %s" % (wf, wf))

rel = (wf_dir / "release-field.yml").read_text()
need = {
    "signing_mode: inline": "official inline signing is required",
    "signer_name: ${{ needs.plan.outputs.signer_name }}": "catalog-wide publisher name",
    "signer_url: ${{ needs.plan.outputs.signer_url }}": "catalog-wide publisher URL",
    "signer_name=$(jq -er .publisherMetadata.name field-release.json)": "bind publisher name to release config",
    "signer_url=$(jq -er .publisherMetadata.url field-release.json)": "bind publisher URL to release config",
    "signing_key: ${{ secrets.signing_key }}": "only the named environment package key",
    "publish: true": "explicit publish is required",
    "require_all_variants: true": "failed or missing platform must never sign",
    "publish_environment: " + b["publishEnvironment"]: "protected publish environment",
    "expected_signer_did: ${{ needs.plan.outputs.signer }}": "expected signer",
    "skip_if_published: true": "never replace an existing version",
    "refs/heads/main": "publish only from main",
    "field-release-publish-": "independent module queues",
    "cancel-in-progress: false": "do not cancel running modules",
    "bash scripts/check-published-releases.sh --gate": "verify existing release",
    "bash scripts/check-published-releases.sh --report": "verify actual published bytes",
    'python3 scripts/check-module-qualification.py "$MODULE"': "require module-specific main CI and qualified Core",
}
for text, why in need.items():
    if rel.count(text) != 1:
        fail("release-field.yml: expected exactly one %s (%s)" % (text, why))
if re.search(r"signing_mode:\s*(external|none)|signing_command:", rel):
    fail("no alternate signing/publish path")
if rel.count("secrets.signing_key") != 1 or "secrets: inherit" in rel:
    fail("unexpected signing secret references")
if "workflow_dispatch:" not in rel or re.search(r"^  (pull_request|push|pull_request_target):", rel, re.M):
    fail("release must be manually dispatched")
if re.search(r"^\s+(runner|build_runners):", rel, re.M) or "vars." in rel or "self-hosted" in rel:
    fail("release must use GitHub-hosted runners only")
for p in sorted(wf_dir.glob("*.yml")):
    if "self-hosted" in p.read_text():
        fail("no self-hosted runner in catalog")
# Paths the action may build: exactly the four Field modules.
paths = sorted(m["path"] for m in b["catalogued"])
want = sorted("submodules/field-wallet/" + x for x in (
    "modules/field_wallet", "modules/field_wallet_ui",
    "sdk/cpp/examples/testimonial-demo", "sdk/cpp/examples/testimonial-demo/ui"))
if paths != want:
    fail("catalogued module paths must be exactly: " + ", ".join(want))

# The action creates packages; none are committed to the catalog.
for f in subprocess.check_output(["git", "ls-files", "--", "*.lgx"], text=True).split():
    if not f.startswith("submodules/"):
        fail("unexpected committed package: " + f)

# No signing code in the catalog: the official reusable action signs.
sign_cmd = re.compile(r"\blgx\s+" + "sign" + r"\b(?!ature)")
for f in subprocess.check_output(["git", "ls-files"], text=True).split("\n"):
    if not f or f.startswith("submodules/") or f.endswith(".lgx"):
        continue
    runnable = f.startswith(("scripts/", ".github/")) or f.endswith(
        (".sh", ".bash", ".zsh", ".py", ".js", ".ts", ".yml", ".yaml", ".mk", "Makefile", ".nix"))
    pth = pathlib.Path(f)
    if runnable and pth.is_file() and sign_cmd.search(pth.read_text(errors="ignore")):
        fail("%s runs a signing command; the catalog only verifies" % f)

# No key material anywhere in the catalog's tracked files.
tracked = subprocess.check_output(["git", "ls-files"], text=True).split("\n")
for f in tracked:
    low = f.lower()
    if re.search(r"\.(jwk|pem|key|p12|pfx)$", low) or "/keys/" in "/" + low or low.startswith("keys/"):
        fail("key-like tracked file: " + f)
for f in tracked:
    if not f or f.startswith("submodules/") or f.endswith(".lgx"):
        continue
    pth = pathlib.Path(f)
    if pth.is_file() and pth.stat().st_size < 1_000_000:
        t = pth.read_text(errors="ignore")
        if re.search(r'"d"\s*:\s*"[A-Za-z0-9_-]{40,}"', t) or ("PRIVATE " + "KEY-----") in t:
            fail("private key material in " + f)

print("release routes OK: strict action %s; resilient index %s; official unpublish %s; protected inline signing; four independent module paths; no manual publish path" % (release_sha[:12], index_sha[:12], action_sha[:12]))
PY
