"""Synthetic manifest/variant gate tests, no build, network, signing or release."""
import copy
import json
import pathlib
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
GATE = ROOT / "scripts/check-release-variants.py"
MAC, LINUX = "darwin-arm64", "linux-amd64"


def manifest(variants=(MAC, LINUX), name="field_wallet"):
    return {
        "name": name, "version": "0.2.0",
        "main": {v: "plugin.dylib" if v == MAC else "plugin.so" for v in variants},
        "hashes": {
            "root": "a"*64, "variants": "b"*64,
            **{"variants/"+v: ("c" if v == MAC else "d")*64 for v in variants},
        },
    }


class VariantGate(unittest.TestCase):
    def run_gate(self, merged=None, single=None, variant=None, config=None, raw=None):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root/"config.json").write_text(json.dumps({"variants": config or f"{MAC},{LINUX}"}))
            args = [sys.executable, str(GATE), "--config", str(root/"config.json")]
            if merged is not None or raw is not None:
                (root/"merged.json").write_text(raw if raw is not None else json.dumps(merged))
                args += ["--manifest", str(root/"merged.json")]
            if single is not None:
                (root/"single.json").write_text(json.dumps(single))
                args += ["--single", str(root/"single.json"), "--variant", variant]
            return subprocess.run(args, text=True, capture_output=True)

    def accept(self, *a, **kw):
        result = self.run_gate(*a, **kw)
        self.assertEqual(result.returncode, 0, result.stderr)

    def refuse(self, *a, **kw):
        result = self.run_gate(*a, **kw)
        self.assertNotEqual(result.returncode, 0, result.stdout)

    def test_both_good_all_four_modules(self):
        for n in ("field_wallet", "field_wallet_ui", "testimonial", "testimonial_ui"):
            for v in (MAC, LINUX):
                self.accept(manifest(name=n), manifest((v,), n), v)

    def test_mac_only_green(self):
        self.refuse(manifest((MAC,)))
        self.refuse(config=MAC)

    def test_filtered_linux_malformed(self):
        for change in ("main", "hashes"):
            m = manifest()
            del m[change][LINUX if change == "main" else "variants/"+LINUX]
            self.refuse(m)
        for bad in ("", "x"*64, None, 4, "f"*63):
            m = manifest()
            m["hashes"]["variants/"+LINUX] = bad
            self.refuse(m)

    def test_extra_or_dev_variant(self):
        self.refuse(manifest((MAC, LINUX, "linux-arm64")))
        self.refuse(manifest((MAC, "linux-amd64-dev")))
        m = manifest()
        m["hashes"]["variants/linux-arm64"] = "e"*64
        self.refuse(m)

    def test_malformed_main_and_duplicate_json_keys(self):
        for bad in ("", "/plugin.so", "../plugin.so", "dir/../plugin.so", "dir\\plugin.so"):
            m = manifest()
            m["main"][LINUX] = bad
            self.refuse(m)
        raw = json.dumps(manifest()).replace('"name":', '"name": "different", "name":')
        self.refuse(raw=raw)

    def test_mismatch_per_variant(self):
        for key in ("main", "hashes", "name", "version"):
            single = manifest((LINUX,))
            if key == "main":
                single[key][LINUX] = "other.so"
            elif key == "hashes":
                single[key]["variants/"+LINUX] = "e"*64
            else:
                single[key] = "other"
            self.refuse(manifest(), single, LINUX)
        self.refuse(manifest(), manifest((MAC,)), LINUX)
        self.refuse(manifest(), manifest(), LINUX)

    def test_matrix_rows_and_exact_package_keys(self):
        config = json.loads((ROOT/"field-release.json").read_text())
        selected = [{"name": m["name"], "path": m["path"], "version": m["version"]}
                    for m in config["catalogued"]]
        with tempfile.TemporaryDirectory() as d:
            pkg = pathlib.Path(d)/"packages.json"
            def run(matrix, module="all", packages=None, check_packages=False):
                args = [sys.executable, str(GATE), "--matrix-json", json.dumps(matrix),
                        "--module", module]
                if check_packages:
                    pkg.write_text(json.dumps(packages))
                    args += ["--packages", str(pkg)]
                return subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
            good = run({"include": selected})
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertEqual(len(good.stdout.splitlines()), 4)
            self.assertEqual(run({"include": selected[:1]}, selected[0]["name"]).returncode, 0)
            keys = {f"{m['name']}-{m['version']}": {} for m in selected}
            self.assertEqual(run({"include": selected}, packages=keys, check_packages=True).returncode, 0)
            for malformed in ({}, {"include": []}, {"include": selected[:-1]},
                              {"include": [selected[0]]*4}, {"include": selected, "extra": True}):
                self.assertNotEqual(run(malformed).returncode, 0)
            for bad in (None, [], {}, {**keys, "other": {}}, dict(list(keys.items())[:-1])):
                self.assertNotEqual(run({"include": selected}, packages=bad, check_packages=True).returncode, 0)

    def test_merged_artifact_identity(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)/"artifacts.json"
            a = {"name": "field_wallet-0.2.0", "id": 7, "digest": "sha256:"+"a"*64,
                 "run": 101, "expired": False}
            def run(artifacts):
                p.write_text(json.dumps(artifacts))
                return subprocess.run([sys.executable, str(GATE), "--artifacts", str(p),
                                       "--run", "101", "--artifact-name", a["name"]],
                                      cwd=ROOT, capture_output=True, text=True)
            good = run([a])
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertEqual(json.loads(good.stdout), a)
            for bad in ([], [a, {**a, "expired": True}],
                        [{**a, "id": 0}], [{**a, "id": "7"}], [{**a, "id": True}],
                        [{**a, "run": 99}], [{**a, "expired": True}], [{**a, "digest": "bad"}]):
                self.assertNotEqual(run(bad).returncode, 0)

    def test_package_wrapper_nested_and_record(self):
        # Fake only the lgx CLI, preserving exact real wrapper paths/commands.
        # JSON is synthetic, not proof that a real LGX verifies.
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            stub = p / "lgx"
            stub.write_text("""#!/usr/bin/env python3
import json, pathlib, sys
f = pathlib.Path(sys.argv[2])
m = json.loads(f.read_text())
if sys.argv[1] == 'verify':
    sys.exit(1 if m.get('invalid') else 0)
elif sys.argv[1] == 'signature':
    if m.get('signatureInspectionFailed'):
        sys.exit(1)
    print(m.get('sig', ''), end='')
elif sys.argv[1] == 'manifest':
    print(json.dumps(m))
else:
    sys.exit(1)
""")
            stub.chmod(0o755)
            env = dict(os.environ, PATH=f"{p}:{os.environ['PATH']}")
            merged = p / "merged.json"
            merged.write_text(json.dumps(manifest()))
            paths = {}
            for variant in (MAC, LINUX):
                base = p / f"lgx-field_wallet-{variant}"
                base.mkdir()
                paths[variant] = base / f"field_wallet-{variant}.lgx"
                paths[variant].write_text(json.dumps(manifest((variant,))))
            artifacts = p / "artifacts.json"
            artifact_data = [{"id": i+2, "name": f"lgx-field_wallet-{v}",
                              "digest": "sha256:"+"a"*64, "run": 101, "expired": False}
                             for i, v in enumerate((MAC, LINUX))]
            artifacts.write_text(json.dumps(artifact_data))
            record = p / "record.json"

            def run(evidence=False):
                args = ["bash", "scripts/check-variant-packages.sh", str(merged), str(p)]
                if evidence:
                    args += [str(artifacts), "101", str(record)]
                return subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True)

            self.assertEqual(run().returncode, 0)
            result = run(True)
            self.assertEqual(result.returncode, 0, result.stderr)
            r = json.loads(record.read_text())
            self.assertEqual(r[LINUX]["artifactId"], 3)
            self.assertEqual(r[LINUX]["variantSha256"], "d"*64)
            self.assertEqual(r[LINUX]["size"], paths[LINUX].stat().st_size)
            check = [sys.executable, str(GATE), "--manifest", str(merged), "--record-json"]
            self.assertEqual(subprocess.run(check+[json.dumps(r)], cwd=ROOT,
                                           capture_output=True).returncode, 0)
            for field, wrong in (("artifactId", 2), ("variantSha256", "e"*64),
                                 ("artifactDigest", None), ("size", 0),
                                 ("unsignedSha256", "not a hash")):
                bad = copy.deepcopy(r)
                bad[LINUX][field] = wrong
                self.assertNotEqual(subprocess.run(check+[json.dumps(bad)], cwd=ROOT,
                                                  capture_output=True).returncode, 0)
            for field, wrong in (("run", 999), ("expired", True), ("digest", None), ("id", "3")):
                bad_artifacts = copy.deepcopy(artifact_data)
                bad_artifacts[1][field] = wrong
                artifacts.write_text(json.dumps(bad_artifacts))
                self.assertNotEqual(run(True).returncode, 0)
            artifacts.write_text(json.dumps(artifact_data+[artifact_data[1]]))
            self.assertNotEqual(run(True).returncode, 0)

            artifacts.write_text(json.dumps(artifact_data))
            # File in a different/flat artifact path cannot stand in for absent Linux.
            paths[LINUX].rename(p / paths[LINUX].name)
            self.assertNotEqual(run().returncode, 0)
            (p / paths[LINUX].name).rename(paths[LINUX])
            extra_file = paths[LINUX].parent / ".unexpected"
            extra_file.write_text("extra")
            self.assertNotEqual(run().returncode, 0)
            extra_file.unlink()
            self.assertEqual(run().returncode, 0)
            bad = manifest((LINUX,))
            bad["hashes"]["variants/"+LINUX] = "e"*64
            paths[LINUX].write_text(json.dumps(bad))
            self.assertNotEqual(run().returncode, 0)
            for bad in ({"invalid": True}, {"sig": "signed"}, {"signatureInspectionFailed": True}):
                paths[LINUX].write_text(json.dumps({**manifest((LINUX,)), **bad}))
                self.assertNotEqual(run().returncode, 0)


if __name__ == "__main__":
    unittest.main()
