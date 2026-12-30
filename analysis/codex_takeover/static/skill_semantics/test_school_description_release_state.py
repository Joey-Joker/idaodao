"""旧发布冻结只描述发布来源，不否决稳定的当前离线审计。"""
import ast
import hashlib
import tempfile
import unittest
from pathlib import Path


BUILDER = Path(__file__).with_name("build_school_description_current.py")
TREE = ast.parse(BUILDER.read_text(encoding="utf-8-sig"))
FUNCTIONS = [node for node in TREE.body if isinstance(node, ast.FunctionDef)
             and node.name in {"source_mismatches", "require_current_sources", "release_source_status"}]
NAMESPACE = {"Path": Path, "ROOT": Path.cwd(), "sha": lambda path: hashlib.sha256(path.read_bytes()).hexdigest()}
exec(compile(ast.Module(body=FUNCTIONS, type_ignores=[]), str(BUILDER), "exec"), NAMESPACE)
source_mismatches = NAMESPACE["source_mismatches"]
require_current_sources = NAMESPACE["require_current_sources"]
release_source_status = NAMESPACE["release_source_status"]


class SchoolDescriptionReleaseStateTests(unittest.TestCase):
 def setUp(self):
  self.temp = tempfile.TemporaryDirectory()
  self.addCleanup(self.temp.cleanup)
  self.root = Path(self.temp.name)
  self.source = self.root / "runtime.py"
  self.source.write_bytes(b"current runtime")
  self.current_hash = hashlib.sha256(self.source.read_bytes()).hexdigest()

 def test_matching_freeze_is_current_release(self):
  status = release_source_status({"sources": {"runtime.py": self.current_hash}}, self.root)
  self.assertEqual(status, {"current": True, "mismatched_sources": []})

 def test_mismatched_freeze_reports_full_path_and_does_not_block_audit(self):
  status = release_source_status({"sources": {"runtime.py": "old-release-hash"}}, self.root)
  self.assertFalse(status["current"])
  self.assertEqual(status["mismatched_sources"], [{
   "path": "runtime.py", "expected_sha256": "old-release-hash", "actual_sha256": self.current_hash}])
  require_current_sources({"runtime.py": self.current_hash}, self.root)

 def test_change_since_current_regression_still_fails_audit(self):
  self.source.write_bytes(b"changed after regression")
  with self.assertRaisesRegex(ValueError, "已验证整合/补充回归后源码已改变"):
   require_current_sources({"runtime.py": self.current_hash}, self.root)


if __name__ == "__main__":
 unittest.main()
