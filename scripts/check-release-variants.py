#!/usr/bin/env python3
"""Strict Field release platform gate. lgx verify checks bytes; this checks policy."""
import argparse
import json
import hashlib
import pathlib
import re

REQUIRED = {"darwin-arm64", "linux-amd64"}
REQUIRED_CSV = "darwin-arm64,linux-amd64"


def unique_object(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError(f"duplicate JSON key: {k}")
        result[k] = v
    return result


def load(path):
    return json.loads(pathlib.Path(path).read_text(), object_pairs_hook=unique_object)


def check_manifest(manifest, variants=REQUIRED):
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    main = manifest.get("main")
    hashes = manifest.get("hashes")
    if not isinstance(main, dict) or set(main) != variants:
        raise ValueError(f"main must contain exactly {sorted(variants)}")
    for value in main.values():
        if (not isinstance(value, str) or not value.strip()
                or any(part in ("", ".", "..") for part in value.split("/"))
                or "\\" in value or "\x00" in value):
            raise ValueError("each variant needs a safe relative main path")
    if not isinstance(hashes, dict) or {
        k for k in hashes if k.startswith("variants/")
    } != {"variants/" + v for v in variants}:
        raise ValueError(f"variant hashes must contain exactly {sorted(variants)}")
    for key in ["root", "variants"] + ["variants/" + v for v in sorted(variants)]:
        if not isinstance(hashes.get(key), str) or not re.fullmatch(
            r"[0-9a-f]{64}", hashes[key]
        ):
            raise ValueError(f"missing/malformed SHA-256: hashes[{key!r}]")
    if any(not isinstance(manifest.get(key), str) or not manifest[key]
           for key in ("name", "version")):
        raise ValueError("manifest name/version missing")


def match_variant(merged, single, variant):
    check_manifest(merged)
    check_manifest(single, {variant})
    if (single["name"], single["version"]) != (merged["name"], merged["version"]):
        raise ValueError(f"{variant}: module/version differs from merged package")
    key = "variants/" + variant
    if single["main"][variant] != merged["main"][variant] or single["hashes"][key] != merged["hashes"][key]:
        raise ValueError(f"{variant}: built main or variant hash differs from merged package")


def artifact_file(directory, filename):
    directory = pathlib.Path(directory)
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError(f"missing/invalid artifact directory {directory}")
    entries = list(directory.iterdir())
    expected = directory / filename
    if entries != [expected] or not expected.is_file() or expected.is_symlink():
        raise ValueError(f"artifact {directory.name} must contain exactly {filename}")
    return expected


def select_artifact(artifacts, expected, run):
    found = [a for a in artifacts if a.get("name") == expected]
    if len(found) != 1:
        raise ValueError(f"expected exactly one artifact {expected}")
    a = found[0]
    if (a.get("expired") is not False or a.get("run") != run
            or type(a.get("id")) is not int or a["id"] <= 0
            or not isinstance(a.get("digest"), str)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", a["digest"])):
        raise ValueError(f"malformed, expired or wrong-run artifact {expected}")
    return a


def artifact_evidence(merged, variant, package, artifacts, run):
    expected = f"lgx-{merged['name']}-{variant}"
    a = select_artifact(artifacts, expected, run)
    p = pathlib.Path(package)
    sha = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(block)
    return {"artifactName": expected, "artifactId": a["id"],
            "artifactDigest": a["digest"], "variantSha256": merged["hashes"]["variants/" + variant],
            "unsignedSha256": sha.hexdigest(), "size": p.stat().st_size}


def validate_record(merged, evidence):
    if not isinstance(evidence, dict) or set(evidence) != REQUIRED:
        raise ValueError("A/B record must contain exact required variant evidence")
    ids = []
    for v, e in evidence.items():
        if (not isinstance(e, dict)
                or set(e) != {"artifactName", "artifactId", "artifactDigest", "variantSha256", "unsignedSha256", "size"}
                or e["artifactName"] != f"lgx-{merged['name']}-{v}"
                or type(e["artifactId"]) is not int or e["artifactId"] <= 0
                or not isinstance(e["artifactDigest"], str)
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", e["artifactDigest"])
                or e["variantSha256"] != merged["hashes"]["variants/" + v]
                or not isinstance(e["unsignedSha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", e["unsignedSha256"])
                or type(e["size"]) is not int or e["size"] <= 0):
            raise ValueError(f"invalid recorded variant evidence: {v}")
        ids.append(e["artifactId"])
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate per-variant artifact ID")


def matrix_rows(config, matrix, module, packages=None):
    selected = [{"name": m["name"], "path": m["path"], "version": m["version"]}
                for m in config["catalogued"] if module == "all" or m["name"] == module]
    if not selected or matrix != {"include": selected}:
        raise ValueError("missing, malformed or unexpected release matrix")
    names = [f"{m['name']}-{m['version']}" for m in selected]
    if len(set(names)) != len(names):
        raise ValueError("duplicate release matrix module/version")
    if packages is not None:
        if not isinstance(packages, dict) or set(packages) != set(names):
            raise ValueError("recorded package keys differ from release matrix")
    return [f"{m['name']}\t{m['version']}" for m in selected]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="field-release.json")
    parser.add_argument("--manifest")
    parser.add_argument("--variant", choices=sorted(REQUIRED))
    parser.add_argument("--single")
    parser.add_argument("--artifact-dir")
    parser.add_argument("--artifact-file")
    parser.add_argument("--artifacts")
    parser.add_argument("--run", type=int)
    parser.add_argument("--package")
    parser.add_argument("--record-json")
    parser.add_argument("--artifact-name")
    parser.add_argument("--matrix-json")
    parser.add_argument("--module")
    parser.add_argument("--packages")
    args = parser.parse_args()
    if bool(args.artifact_dir) != bool(args.artifact_file):
        parser.error("--artifact-dir and --artifact-file require each other")
    if any(x is not None for x in (args.artifacts, args.run, args.package, args.artifact_name)) and not (
        args.artifacts and args.run and (
            (args.package and args.single and not args.artifact_name)
            or (args.artifact_name and not args.package and not args.single)
        )
    ):
        parser.error("artifact inspection requires --artifacts, --run and either --artifact-name or a per-variant package")
    if any(x is not None for x in (args.matrix_json, args.module, args.packages)) and not (
        args.matrix_json and args.module
    ):
        parser.error("--matrix-json and --module require each other")
    if args.record_json and not args.manifest:
        parser.error("--record-json requires --manifest")
    if bool(args.variant) != bool(args.single) or (args.single and not args.manifest):
        parser.error("--variant and --single require each other and --manifest")
    try:
        config = load(args.config)
        if config.get("variants") != REQUIRED_CSV:
            raise ValueError(f"release config must request exactly {REQUIRED_CSV}")
        if args.matrix_json:
            packages = load(args.packages) if args.packages else None
            if args.packages and not isinstance(packages, dict):
                raise ValueError("recorded packages must be an object")
            rows = matrix_rows(config, json.loads(args.matrix_json, object_pairs_hook=unique_object),
                               args.module, packages)
            print("\n".join(rows))
            return
        if args.artifact_name:
            print(json.dumps(select_artifact(load(args.artifacts), args.artifact_name, args.run), sort_keys=True))
            return
        if args.artifact_dir:
            artifact_file(args.artifact_dir, args.artifact_file)
        if args.manifest:
            manifest = load(args.manifest)
            check_manifest(manifest)
            if args.single:
                match_variant(manifest, load(args.single), args.variant)
                if args.artifacts:
                    print(json.dumps(artifact_evidence(
                        manifest, args.variant, args.package, load(args.artifacts), args.run
                    ), sort_keys=True))
                    return
            if args.record_json:
                validate_record(manifest, json.loads(args.record_json, object_pairs_hook=unique_object))
        print("release variants OK:", args.manifest or args.config, args.variant or "")
    except (OSError, TypeError, ValueError, KeyError, AttributeError) as exc:
        parser.exit(1, f"STOP (release variants): {exc}\n")


if __name__ == "__main__":
    main()
