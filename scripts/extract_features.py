"""Build numeric features with source identities and hashes of the actual code."""

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ml"))

from feature_extractors.extractor import extract_features  # noqa: E402


def build_feature_rows(records, human_dir, ai_dir):
    rows = []
    errors = 0
    for record in records:
        if record["label"] == "human":
            path = human_dir / record["repo"].replace("/", "__") / record["relative_path"]
        elif record["label"] == "ai":
            path = ai_dir / record["relative_path"]
        else:
            raise ValueError(f"Unknown label: {record['label']}")
        try:
            code = path.read_text(encoding="utf-8")
            features = extract_features(code)
        except (OSError, UnicodeError, SyntaxError, ValueError):
            errors += 1
            continue
        rows.append(
            {
                **features,
                "label": record["label"],
                "source": record["repo"],
                "sample_sha256": hashlib.sha256(code.encode("utf-8")).hexdigest(),
            }
        )
    return rows, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "datasets" / "features.csv")
    args = parser.parse_args()
    human_dir = ROOT / "datasets" / "human"
    ai_dir = ROOT / "datasets" / "ai"
    records = json.loads((human_dir / "metadata.json").read_text())
    records += json.loads((ai_dir / "metadata.json").read_text())
    rows, errors = build_feature_rows(records, human_dir, ai_dir)
    if not rows:
        raise SystemExit("No features extracted; existing features.csv was not changed.")
    output = args.output
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(
        f"Wrote {len(rows)} rows; skipped {errors} unreadable samples. Provenance is not a feature."
    )


if __name__ == "__main__":
    main()
