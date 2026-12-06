import base64
import json
import unittest
from publishers import authorised

class PublisherTests(unittest.TestCase):
    def test_uses_canonical_account_or_default_branch_grant(self):
        record = {"repository": "https://github.com/sample-org/audio"}
        def lookup(path):
            self.assertEqual(path,"repos/sample-org/audio/contents/.github/blyx-publishers.json")
            return {"type":"file","size":26,"encoding":"base64","content":base64.b64encode(json.dumps({"github":["Alice"]}).encode()).decode()}
        self.assertTrue(authorised(record,"sample-org",lambda _:self.fail()))
        self.assertTrue(authorised(record,"alice",lookup))
        self.assertFalse(authorised(record,"bob",lookup))
        self.assertFalse(authorised(record,"bob",lambda _:None))

if __name__ == "__main__":
    unittest.main()
