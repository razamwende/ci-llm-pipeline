import pytest
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))


class TestDocsCheck:
    def test_check_file_docs_missing_docstring(self, tmp_path):
        from ai_docs_check import check_file_docs
        py_file = tmp_path / "test.py"
        py_file.write_text("def foo(x: int) -> int:\n    return x\n")
        issues = check_file_docs(str(py_file))
        types = [i["type"] for i in issues]
        assert "missing_docstring" in types

    def test_check_file_docs_complete(self, tmp_path):
        from ai_docs_check import check_file_docs
        py_file = tmp_path / "test.py"
        py_file.write_text(
            'def foo(x: int) -> int:\n    """Retourne x."""\n    return x\n'
        )
        issues = check_file_docs(str(py_file))
        # Pas de missing_docstring ni missing_return_type
        blocking = [i for i in issues if i["type"] in ("missing_docstring", "missing_return_type")]
        assert len(blocking) == 0

    def test_check_file_docs_ignores_dunder(self, tmp_path):
        from ai_docs_check import check_file_docs
        py_file = tmp_path / "test.py"
        py_file.write_text(
            "class Foo:\n    def __init__(self):\n        pass\n    def __str__(self):\n        return 'Foo'\n"
        )
        issues = check_file_docs(str(py_file))
        elements = [i["element"] for i in issues]
        assert "__init__" not in elements
        assert "__str__" not in elements

    def test_check_nonexistent_file(self):
        from ai_docs_check import check_file_docs
        issues = check_file_docs("/nonexistent/file.py")
        assert issues == []


class TestCommon:
    def test_save_report(self, tmp_path, monkeypatch):
        from common import save_report, REPORTS_DIR
        import common
        # Rediriger vers tmp_path
        monkeypatch.setattr(common, "REPORTS_DIR", tmp_path)
        
        save_report("test", {"key": "value"}, "# Test")
        
        assert (tmp_path / "test.json").exists()
        assert (tmp_path / "test.md").exists()
        
        data = json.loads((tmp_path / "test.json").read_text())
        assert data["key"] == "value"