import json
from pathlib import Path
import tempfile
import unittest
from release_policy import apply_policy


class PolicyTests(unittest.TestCase):
    def apply(self, policy):
        groups = {"sample": [{"version": "1.0.0"}, {"version": "1.0.1"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "policy.json"
            path.write_text(json.dumps(policy))
            apply_policy(groups, path)
        return groups["sample"]

    def test_preserves_locked_releases(self):
        first, second = self.apply({"sample": {"deprecated": "Use successor.", "yanked": {"1.0.1": "Wrong sample."}}})
        self.assertEqual(first, {"version": "1.0.0", "deprecated": "Use successor."})
        self.assertEqual(second["version"], "1.0.1")
        self.assertEqual(second["yanked"], "Wrong sample.")

    def test_rejects_missing_release_and_invalid_notices(self):
        for data in ({"oops": {}}, {"sample": {"yanked": {"2.0.0": "oops"}}}, {"sample": {"deprecated": " "}}, {"sample": {"other": True}}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.apply(data)


if __name__ == "__main__":
    unittest.main()
