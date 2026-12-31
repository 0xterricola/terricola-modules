"""Check actual release verification semantics with synthetic manifests."""
import copy
import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location("published", pathlib.Path(__file__).resolve().parents[1] / "check-published-releases.py")
published = importlib.util.module_from_spec(spec)
spec.loader.exec_module(published)

class ReleaseEvidence(unittest.TestCase):
    def setUp(self):
        self.m = {"name": "field_wallet", "version": "0.2.0",
                  "main": {"darwin-arm64": "lib.dylib", "linux-amd64": "lib.so"},
                  "hashes": {"root": "a"*64, "variants": "b"*64,
                             "variants/darwin-arm64": "c"*64, "variants/linux-amd64": "d"*64}}
        self.did = "did:jwk:fixture"
        self.sig = {"did": self.did}
        self.side = {"sha256": "e"*64, "size": 10, "publisherRef": "field_wallet-v0.2.0",
                     "rootHash": "a"*64, "manifest": copy.deepcopy(self.m),
                     "signature": copy.deepcopy(self.sig), "builtVariants": ["darwin-arm64", "linux-amd64"],
                     "missingVariants": []}

    def check(self):
        published.verify_evidence(self.m, self.sig, self.side, "e"*64, 10,
                                  {"name": "field_wallet", "version": "0.2.0"}, self.did)

    def test_full(self):
        self.check()

    def test_partial(self):
        del self.m["main"]["darwin-arm64"]
        del self.m["hashes"]["variants/darwin-arm64"]
        self.side["manifest"] = copy.deepcopy(self.m)
        self.side["builtVariants"] = ["linux-amd64"]
        self.side["missingVariants"] = ["darwin-arm64"]
        with self.assertRaises(ValueError):
            self.check()

    def test_wrong_signer(self):
        self.sig["did"] = self.side["signature"]["did"] = "did:jwk:wrong"
        with self.assertRaises(ValueError):
            self.check()

    def test_sidecar_mismatch(self):
        for key, wrong in (("sha256", "f"*64), ("size", 11), ("publisherRef", "other"),
                           ("rootHash", "f"*64), ("signature", {}), ("manifest", {}),
                           ("builtVariants", ["linux-amd64"]), ("missingVariants", ["darwin-arm64"])):
            old = self.side[key]
            self.side[key] = wrong
            with self.assertRaises(ValueError, msg=key):
                self.check()
            self.side[key] = old

    def test_publisher_metadata_required_only_for_new_binding(self):
        publisher = {"name": "Terricola", "url": "https://terricola.wei.limo"}
        module = {"name": "field_wallet", "version": "0.2.0"}
        with self.assertRaises(ValueError):
            published.verify_evidence(self.m, self.sig, self.side, "e"*64, 10, module, self.did, publisher)
        self.sig["signer"] = publisher
        self.side["signature"] = copy.deepcopy(self.sig)
        published.verify_evidence(self.m, self.sig, self.side, "e"*64, 10, module, self.did, publisher)
        self.sig["signer"] = {**publisher, "name": "Wrong"}
        self.side["signature"] = copy.deepcopy(self.sig)
        with self.assertRaises(ValueError):
            published.verify_evidence(self.m, self.sig, self.side, "e"*64, 10, module, self.did, publisher)

    def test_mixed_release_bindings(self):
        old_module = {"name": "field_wallet", "version": "0.2.0"}
        old_ui = {"name": "field_wallet_ui", "version": "0.2.0"}
        new_ui = {"name": "field_wallet_ui", "version": "0.2.1"}
        old = {"sourceRevision": "old", "catalogRepository": "example/catalog", "catalogued": [old_module, old_ui], "expectedSignerDid": self.did}
        historical = {"catalogRevision": "old-catalog", "sha256": "e"*64, "size": 10}
        new = {**old, "sourceRevision": "new", "catalogued": [old_module, new_ui],
               "publisherMetadata": {"name": "Terricola", "url": "https://terricola.wei.limo"},
               "historicalReleaseBindings": {"field_wallet-v0.2.0": historical, "field_wallet_ui-v0.2.0": historical}}
        self.assertEqual(published.release_binding(new, old_module, "field_wallet-v0.2.0", "old-catalog", old), (self.did, None, historical))
        self.assertEqual(published.release_binding(new, new_ui, "field_wallet_ui-v0.2.1", "new-catalog", new), (self.did, new["publisherMetadata"], None))
        with self.assertRaises(ValueError):
            published.release_binding(new, old_module, "field_wallet-v0.2.0", "moved", old)
        with self.assertRaises(ValueError):
            published.release_binding(new, new_ui, "field_wallet_ui-v0.2.1", "old-catalog", old)

if __name__ == "__main__":
    unittest.main()
