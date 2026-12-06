"""Feature manifests must describe the code read from disk, not stale hashes."""

import hashlib
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "feature_script", Path(__file__).resolve().parents[2] / "scripts" / "extract_features.py"
)
feature_script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(feature_script)


def test_feature_extraction_records_real_source_and_hash(tmp_path):
    human = tmp_path / "human"
    ai = tmp_path / "ai"
    (human / "org__repo").mkdir(parents=True)
    ai.mkdir()
    code = "def add(a, b):\n    return a + b\n"
    (human / "org__repo" / "example.py").write_text(code)
    rows, errors = feature_script.build_feature_rows(
        [
            {
                "repo": "org/repo",
                "relative_path": "example.py",
                "label": "human",
                "sha256": "stale",
            },
            {"repo": "generator", "relative_path": "missing.py", "label": "ai"},
        ],
        human,
        ai,
    )
    assert errors == 1
    assert rows[0]["source"] == "org/repo"
    assert rows[0]["sample_sha256"] == hashlib.sha256(code.encode()).hexdigest()
    assert rows[0]["num_functions"] == 1
