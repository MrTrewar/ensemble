import json
import os
import subprocess
import sys
import pytest
from conftest import make_ensemble_json
from review import load_files, apply_ensemble_defaults

WORKTREE = "/Users/gerorawert/.config/superpowers/worktrees/ensemble/phase-2-review-interface"


class TestLoadFiles:
    def test_single_file(self, tmp_path):
        f = tmp_path / "result.json"
        f.write_text(json.dumps(make_ensemble_json({"name": "Müller"})))
        reviews = load_files([str(f)])
        assert len(reviews) == 1
        assert reviews[0].label == "result"

    def test_label_is_stem_without_extension(self, tmp_path):
        f = tmp_path / "my-contract.json"
        f.write_text(json.dumps(make_ensemble_json({"x": "1"})))
        reviews = load_files([str(f)])
        assert reviews[0].label == "my-contract"

    def test_directory_loads_all_json_files(self, tmp_path):
        (tmp_path / "a.json").write_text(json.dumps(make_ensemble_json({"x": "1"})))
        (tmp_path / "b.json").write_text(json.dumps(make_ensemble_json({"x": "2"})))
        (tmp_path / "notes.txt").write_text("ignored")
        reviews = load_files([str(tmp_path)])
        assert len(reviews) == 2

    def test_invalid_json_exits_with_code_1(self, tmp_path):
        f = tmp_path / "bad.json"
        f.write_text("not valid json {{")
        with pytest.raises(SystemExit) as exc:
            load_files([str(f)])
        assert exc.value.code == 1

    def test_invalid_schema_exits_with_code_1(self, tmp_path):
        f = tmp_path / "wrong.json"
        f.write_text(json.dumps({"unexpected": "structure"}))
        with pytest.raises(SystemExit) as exc:
            load_files([str(f)])
        assert exc.value.code == 1

    def test_empty_directory_exits_with_code_1(self, tmp_path):
        with pytest.raises(SystemExit) as exc:
            load_files([str(tmp_path)])
        assert exc.value.code == 1

    def test_multiple_files(self, tmp_path):
        f1 = tmp_path / "a.json"
        f2 = tmp_path / "b.json"
        f1.write_text(json.dumps(make_ensemble_json({"x": "1"})))
        f2.write_text(json.dumps(make_ensemble_json({"x": "2"})))
        reviews = load_files([str(f1), str(f2)])
        assert len(reviews) == 2


class TestApplyEnsembleDefaults:
    def test_all_fields_get_ensemble_source(self, tmp_path):
        f = tmp_path / "r.json"
        f.write_text(json.dumps(make_ensemble_json({"name": "Müller", "amount": "5000"})))
        reviews = load_files([str(f)])
        apply_ensemble_defaults(reviews)
        assert reviews[0].decisions["name"].source == "ensemble"
        assert reviews[0].decisions["amount"].source == "ensemble"

    def test_value_matches_field_result_value(self, tmp_path):
        f = tmp_path / "r.json"
        f.write_text(json.dumps(make_ensemble_json({"name": "Müller GmbH"})))
        reviews = load_files([str(f)])
        apply_ensemble_defaults(reviews)
        assert reviews[0].decisions["name"].value == "Müller GmbH"


class TestMainCLI:
    def test_excel_mode_without_output_exits_with_code_2(self, tmp_path):
        f = tmp_path / "result.json"
        f.write_text(json.dumps(make_ensemble_json({"x": "1"})))
        result = subprocess.run(
            [sys.executable, "review.py", "--mode", "excel", str(f)],
            capture_output=True,
            text=True,
            cwd=WORKTREE,
        )
        assert result.returncode == 2

    def test_excel_mode_exports_file(self, tmp_path):
        f = tmp_path / "result.json"
        f.write_text(json.dumps(make_ensemble_json({"name": "Müller"})))
        out = tmp_path / "export.xlsx"
        result = subprocess.run(
            [sys.executable, "review.py", "--mode", "excel", str(f), "--output", str(out)],
            capture_output=True,
            text=True,
            cwd=WORKTREE,
        )
        assert result.returncode == 0
        assert out.exists()
        assert "Exported to" in result.stdout

    def test_missing_mode_exits_with_nonzero(self, tmp_path):
        result = subprocess.run(
            [sys.executable, "review.py", "somefile.json"],
            capture_output=True,
            text=True,
            cwd=WORKTREE,
        )
        assert result.returncode != 0
