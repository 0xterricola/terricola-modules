#!/usr/bin/env python3
"""Verify existing/published official-action releases, not a pre-built set."""
import argparse
import hashlib
import importlib.util
import json
import os
import pathlib
import subprocess
import tempfile

spec = importlib.util.spec_from_file_location("variants", pathlib.Path(__file__).with_name("check-release-variants.py"))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
REQUIRED = gate.REQUIRED


def command(*args):
    return subprocess.check_output(args, stderr=subprocess.PIPE)


def gh_json(*args):
    return json.loads(command("gh", *args))


def verify_evidence(manifest, signature, side, sha, size, module, did):
    name, version = module["name"], module["version"]
    if (manifest.get("name"), manifest.get("version")) != (name, version):
        raise ValueError("incorrect module/version")
    if not isinstance(signature, dict) or signature.get("did") != did:
        raise ValueError("unexpected/missing signer")
    gate.check_manifest(manifest, REQUIRED)
    expected = dict(sha256=sha, size=size, publisherRef=f"{name}-v{version}",
                    manifest=manifest, signature=signature, rootHash=manifest["hashes"]["root"])
    if any(side.get(k) != v for k, v in expected.items()):
        raise ValueError("sidecar differs from actual signed package")
    built, missing = side.get("builtVariants"), side.get("missingVariants")
    if not isinstance(built, list) or sorted(built) != sorted(REQUIRED) or missing != []:
        raise ValueError("sidecar does not record both platforms")


def check_release(config, module, gate_only=False):
    name, version = module["name"], module["version"]
    tag, asset_name = f"{name}-v{version}", f"{name}-{version}.lgx"
    repo = config["catalogRepository"]
    try:
        release = gh_json("api", f"repos/{repo}/releases/tags/{tag}")
    except subprocess.CalledProcessError as e:
        if b"HTTP 404" in e.stderr:
            if gate_only:
                print(f"Ready to publish: {tag} (not published)")
                return
            raise ValueError(f"{tag}: not published") from None
        raise
    if release.get("draft") or release.get("prerelease"):
        raise ValueError(f"{tag}: unexpected draft/prerelease")
    names = [x["name"] for x in release["assets"]]
    if sorted(names) != sorted([asset_name, "sidecar.json"]):
        raise ValueError(f"{tag}: incomplete/unexpected existing assets; review before any replacement")
    ref = gh_json("api", f"repos/{repo}/git/ref/tags/{tag}")["object"]
    if ref["type"] != "commit":
        raise ValueError(f"{tag}: unexpected annotated/non-commit tag")
    bound = json.loads(command("git", "show", f"{ref['sha']}:field-release.json"))
    if bound != config:
        raise ValueError(f"{tag}: catalog source/signing binding differs")
    with tempfile.TemporaryDirectory() as temp:
        for file in (asset_name, "sidecar.json"):
            command("gh", "release", "download", tag, "--repo", repo, "-p", file, "-D", temp)
        p = pathlib.Path(temp)/asset_name
        command("lgx", "verify", str(p))
        digest = hashlib.sha256()
        with p.open("rb") as f:
            for block in iter(lambda: f.read(1024*1024), b""):
                digest.update(block)
        verify_evidence(
            json.loads(command("lgx", "manifest", str(p), "--json")),
            json.loads(command("lgx", "signature", str(p))),
            json.loads((pathlib.Path(temp)/"sidecar.json").read_text()),
            digest.hexdigest(), p.stat().st_size, module, config["expectedSignerDid"])
    print(f"COMPLETE {tag}: both platforms, signed by expected DID")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("gate", "report", "complete"))
    parser.add_argument("module", nargs="?")
    a = parser.parse_args()
    config = json.loads(pathlib.Path("field-release.json").read_text())
    if os.environ.get("GITHUB_REPOSITORY", config["catalogRepository"]) != config["catalogRepository"]:
        raise ValueError("not the canonical catalog")
    modules = [m for m in config["catalogued"] if a.mode == "complete" or m["name"] == a.module]
    if not modules:
        raise ValueError("unknown module")
    for module in modules:
        check_release(config, module, a.mode == "gate")


if __name__ == "__main__":
    import sys
    try:
        sys.argv[1:2] = [sys.argv[1].removeprefix("--")] if len(sys.argv) > 1 else []
        main()
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as e:
        raise SystemExit(f"STOP (published releases): {e}")
