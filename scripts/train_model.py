"""Train an explicit evaluation experiment without replacing the deployed model."""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import xgboost as xgb
from sklearn.metrics import classification_report, roc_auc_score
from sklearn.model_selection import cross_val_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ml"))

from evaluation.splitting import prepare_dataset, split_dataset, validation_folds  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=ROOT / "datasets" / "features.csv")
    parser.add_argument("--split", choices=["source", "sample"], default="source")
    parser.add_argument("--output", type=Path, default=ROOT / "models" / "artifacts" / "evaluation")
    args = parser.parse_args()
    try:
        frame, features = prepare_dataset(pd.read_csv(args.features))
        train, test = split_dataset(frame, args.split)
        train_frame = frame.iloc[train].reset_index(drop=True)
        folds = validation_folds(train_frame, args.split)
    except ValueError as exc:
        parser.error(str(exc))
    if args.output.resolve() == (ROOT / "ml" / "models").resolve():
        parser.error("Use an experiment output directory; deployed models require separate review.")
    model = xgb.XGBClassifier(
        n_estimators=300,
        max_depth=6,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        eval_metric="logloss",
        random_state=42,
        n_jobs=-1,
    )
    x_train = train_frame[features].to_numpy()
    y_train = (train_frame["label"] == "ai").astype(int).to_numpy()
    x_test = frame.iloc[test][features].to_numpy()
    y_test = (frame.iloc[test]["label"] == "ai").astype(int).to_numpy()
    scores = cross_val_score(
        model, x_train, y_train, cv=folds, scoring="roc_auc", error_score="raise"
    )
    model.fit(x_train, y_train)
    auc = roc_auc_score(y_test, model.predict_proba(x_test)[:, 1])
    warning = (
        "Sample-level baseline only; source and label may be confounded. "
        "Not evidence of general authorship detection accuracy."
    )
    meta = {
        "features": features,
        "num_features": len(features),
        "split_mode": args.split,
        "cv_auc_mean": float(scores.mean()),
        "cv_auc_std": float(scores.std()),
        "test_auc": float(auc),
        "train_size": len(train),
        "test_size": len(test),
        "seed": 42,
        "cv_folds": len(folds),
        "deduplicated_by": "sample_sha256",
        "train_sources": sorted(set(frame.iloc[train]["source"])),
        "test_sources": sorted(set(frame.iloc[test]["source"])),
        "limitations": [warning]
        if args.split == "sample"
        else ["Results cover only these held-out sources; dataset labels need provenance review."],
    }
    args.output.mkdir(parents=True, exist_ok=True)
    model.save_model(str(args.output / "codesense_xgb.json"))
    (args.output / "model_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(classification_report(y_test, model.predict(x_test), target_names=["human", "ai"]))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
