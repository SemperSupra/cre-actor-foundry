import unittest
from unittest.mock import Mock, patch

from cre_foundry import association as lab
from cre_foundry.projection import sample


def paired(size, ro, connected, identity="storage"):
    m = Mock(version="mock", retired=True)
    m.__enter__ = Mock(return_value=m)
    m.__exit__ = Mock(return_value=False)
    item = sample(size, ro)
    item["query-block"]["device"] = "specimen"
    if connected:
        item["query-block"]["qdev"] = identity
        item["query-block"]["io-status"] = "ok"
    m.observe.return_value = item
    m.inventory.return_value = connected
    m.verify_host.return_value = {"bytes": size << 20, "readonly": ro or not connected}
    return m


class AssociationTests(unittest.TestCase):
    def test_decoy_and_missing_inventory(self):
        def inventory(*names):
            return lab.corroborate([{"devices": [dict(qdev_id=n, id=dict(vendor=0x1af4,
                                                                          device=0x1001))
                                               for n in names]}])
        self.assertIsNone(inventory())
        self.assertIsNone(inventory("storage"))
        self.assertIsNone(inventory("storage", "storage", "unrelated"))
        self.assertFalse(inventory("unrelated"))
        self.assertTrue(inventory("unrelated", "storage"))

    def test_inference_is_field_independent_and_rejects_ties(self):
        rows = [dict(paths=["common", "link"], present=True), dict(paths=["common"], present=False)]
        self.assertEqual(lab.worker({"examples": rows})["path"], "link")
        rows[0]["paths"].append("ambiguous")
        self.assertIsNone(lab.worker({"examples": rows}))
        self.assertIsNone(lab.worker({"examples": rows, "changed": ["link", "ambiguous"]}))
        self.assertIsNone(lab.worker({"examples": rows, "changed": ["common"]}))
        self.assertEqual(lab.worker({"examples": rows, "changed": ["link"]})["path"], "link")

    def test_lifecycle_and_attachment_contrast(self):
        with patch.object(lab, "Paired", paired):
            result = lab.run()
        self.assertEqual(len(result["trials"]), 8)
        self.assertEqual(set(result["controls"].values()), {"unknown"})
        first, restored = result["trials"][:2]
        self.assertEqual(first["baseline"], restored["baseline"])
        self.assertEqual(first["finding"]["reasons"], ["no-consumer"])
        self.assertEqual(restored["finding"]["status"], "ready")
        self.assertEqual(result["trials"][-2]["finding"]["reasons"],
                         ["no-consumer", "read-only", "undersized"])

    def test_missing_consumer_is_never_ready(self):
        with self.assertRaises(ValueError):
            lab.check(dict(status="ready", reasons=[], short_bytes=0), False, False, 6, 6)
