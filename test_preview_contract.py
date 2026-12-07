import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

from preview_contract import ContractError, MAX_BYTES, compare, main, read_manifest

ROOT = Path(__file__).resolve().parent


class PreviewContractTests(unittest.TestCase):
    def setUp(self):
        self.preview = read_manifest(ROOT / "preview.json")
        self.publish = read_manifest(ROOT / "publish.json")

    def test_demo(self):
        report = compare(self.preview, self.publish)
        self.assertEqual((report["status"], report["blockers"], report["review_items"]), ("BLOCK", 3, 1))
        self.assertEqual([f["code"] for f in report["findings"]],
                         ["renamed_field", "changed_default", "added_optional_field", "changed_required"])

    def test_identical_and_reordered_contracts(self):
        right = copy.deepcopy(self.preview)
        right["fields"].reverse()
        self.assertEqual(compare(self.preview, right)["status"], "READY")

    def test_missing_approved_field_blocks(self):
        right = copy.deepcopy(self.preview)
        right["fields"].pop()
        self.assertEqual(compare(self.preview, right)["findings"][0]["code"], "missing_field")

    def test_optional_addition_requires_review(self):
        right = copy.deepcopy(self.preview)
        right["fields"].append(self.publish["fields"][-1])
        self.assertEqual(compare(self.preview, right)["status"], "REVIEW")

    def test_required_addition_blocks_even_with_default(self):
        right = copy.deepcopy(self.preview)
        right["fields"].append({**self.publish["fields"][-1], "required": True})
        self.assertEqual(compare(self.preview, right)["findings"][0]["code"], "added_required_field")

    def test_new_type_and_default_each_reported(self):
        original = {"id": "count", "name": "count", "type": "integer", "required": False, "default": 0}
        changed = {**original, "type": "boolean", "default": False}
        report = compare({"form_id": "f", "fields": [original]}, {"form_id": "f", "fields": [changed]})
        self.assertEqual([f["code"] for f in report["findings"]], ["changed_type", "changed_default"])

    def test_explicit_zero_is_not_missing_default(self):
        self.preview["fields"][-1]["default"] = 0
        right = copy.deepcopy(self.preview)
        del right["fields"][-1]["default"]
        self.assertEqual(compare(self.preview, right)["findings"][0]["code"], "changed_default")

    def test_boolean_cannot_be_integer_default(self):
        right = copy.deepcopy(self.preview)
        right["fields"][-1]["default"] = True
        with self.assertRaises(ContractError):
            compare(self.preview, right)

    def test_no_coercion_or_unknown_manifest_properties(self):
        for patch in [{"required": 1}, {"type": []}, {"default": None}, {"secret": "ignored?"}]:
            with self.subTest(patch=patch):
                right = copy.deepcopy(self.preview)
                right["fields"][0].update(patch)
                with self.assertRaises(ContractError):
                    compare(self.preview, right)

    def test_duplicate_ids_and_names_rejected(self):
        for key in ["id", "name"]:
            with self.subTest(key=key):
                right = copy.deepcopy(self.preview)
                right["fields"][1][key] = right["fields"][0][key]
                with self.assertRaises(ContractError):
                    compare(self.preview, right)

    def test_different_forms_rejected(self):
        with self.assertRaises(ContractError):
            compare(self.preview, {**self.preview, "form_id": "other"})

    def test_reports_do_not_include_default_values(self):
        body = json.dumps(compare(self.preview, self.publish))
        self.assertNotIn("beginner", body)
        self.assertNotIn("advanced", body)

    def test_cli_status_and_report(self):
        for file, expected in [("publish.json", 1), ("preview.json", 0)]:
            stream = io.StringIO()
            with contextlib.redirect_stdout(stream):
                self.assertEqual(main([str(ROOT / "preview.json"), str(ROOT / file)]), expected)
            self.assertIn("findings", json.loads(stream.getvalue()))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "review.json"
            right = copy.deepcopy(self.preview)
            right["fields"].append(self.publish["fields"][-1])
            path.write_text(json.dumps(right), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main([str(ROOT / "preview.json"), str(path)]), 3)

    def test_bad_artifacts_fail_closed_through_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            for raw in [b'{"form_id":"a","form_id":"b","fields":[]}', b'{"x":NaN}',
                        b'\xff', b'[' * 2000, b' ' * (MAX_BYTES + 1),
                        b'{"form_id":"f","fields":[{"id":"x","name":"x","type":"text","required":false,"default":"\\ud800"}]}']:
                with self.subTest(raw=raw[:20]):
                    path.write_bytes(raw)
                    output, errors = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                        self.assertEqual(main([str(ROOT / "preview.json"), str(path)]), 2)
                    self.assertEqual(output.getvalue(), "")
                    self.assertIn("Invalid input:", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
