"""Check the user-facing publish command with an actual committed package."""
import contextlib
import hashlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from publish import main, submit_pr


class PublishTests(unittest.TestCase):
    def test_offline_checks_pinned_example_and_matches_submitted_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git","init","-q",tmp],check=True)
            (root/"examples").mkdir()
            (root/"Blyx.toml").write_text('[package]\nname="mean"\nversion="1.0.0"\nlicense="MIT"\ndescription="A mean."\nrepository="https://github.com/sample/mean"\n')
            (root/"mean.blyx").write_text('pub fn mean() -> i64 { 1 }\n')
            (root/"LICENSE").write_text("MIT\n")
            (root/"examples/main.blyx").write_text('use vendor::mean::mean; fn main() { println!(mean()); }\n')
            (root/"examples/expected.txt").write_text("1\n")
            subprocess.run(["git","add","."],cwd=root,check=True)
            subprocess.run(["git","-c","user.name=Nest test","-c","user.email=test@localhost","commit","-qm","Package"],cwd=root,check=True)
            output = io.StringIO()
            with patch("publish.token",side_effect=AssertionError("dry run requested credentials")), contextlib.redirect_stdout(output):
                main([tmp,"--dry-run"])
            expected = output.getvalue().split("SHA-256 ")[1].strip()
            (root/"examples/expected.txt").write_text("uncommitted\n")
            def review(api,record,files):
                self.assertEqual(expected,record["sha256"])
                self.assertEqual(hashlib.sha256(files[1][1]).hexdigest(),expected)
                self.assertEqual([n for n,b in files],["entries/mean/1.0.0.json","archives/mean/1.0.0.zip"])
                return "test review"
            with patch("publish.token", return_value="test"), patch("publish.submit_pr",side_effect=review):
                main([tmp])
            self.assertFalse((root/"entries").exists())

    def test_requires_write_access_and_public_source(self):
        class API:
            def call(self, method, path):
                if path == "user": return {"login":"alice"}
                return {"private":False,"permissions":{"push":False}}
        with self.assertRaisesRegex(ValueError,"maintainer"):
            submit_pr(API(),{"repository":"https://github.com/sample/mean"},[])

if __name__ == "__main__":
    unittest.main()
