"""Validate provenance and prevent exact duplicates from crossing evaluation splits."""

import numpy as np
import pandas as pd
from sklearn.model_selection import (
    GroupShuffleSplit,
    StratifiedGroupKFold,
    StratifiedKFold,
    train_test_split,
)

METADATA_COLUMNS = frozenset({"label", "source", "sample_sha256"})


def prepare_dataset(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    missing = METADATA_COLUMNS - set(frame.columns)
    if missing:
        raise ValueError("Missing provenance columns. Run scripts/extract_features.py first.")
    if frame.empty or frame[list(METADATA_COLUMNS)].isna().any().any():
        raise ValueError("Dataset must contain non-empty provenance and labels.")
    if set(frame["label"]) != {"human", "ai"}:
        raise ValueError("Dataset must contain both human and ai labels, and no other labels.")
    if not frame["sample_sha256"].map(lambda value: isinstance(value, str)).all():
        raise ValueError("Every sample must have a SHA-256 content hash.")
    if not frame["source"].map(lambda value: isinstance(value, str)).all():
        raise ValueError("Every sample must have a non-empty source.")
    if not frame["sample_sha256"].str.fullmatch(r"[0-9a-f]{64}").all():
        raise ValueError("Every sample must have a SHA-256 content hash.")
    if frame["source"].str.strip().eq("").any():
        raise ValueError("Every sample must have a non-empty source.")
    conflicts = frame.groupby("sample_sha256")["label"].nunique()
    if (conflicts > 1).any():
        raise ValueError("Identical source content has conflicting authorship labels.")
    features = [column for column in frame.columns if column not in METADATA_COLUMNS]
    if not features:
        raise ValueError("Dataset contains no numeric features.")
    values = frame[features].apply(pd.to_numeric, errors="raise")
    if not np.isfinite(values.to_numpy(dtype=float)).all():
        raise ValueError("Features must be finite numeric values.")
    clean = frame.copy()
    clean["source"] = clean["source"].str.strip()
    clean[features] = values
    clean = clean.drop_duplicates("sample_sha256").reset_index(drop=True)
    return clean, features


def split_dataset(frame: pd.DataFrame, mode: str, test_size: float = 0.2, seed: int = 42):
    """Source mode holds entire repositories or generator datasets out of training."""
    if not 0 < test_size < 1:
        raise ValueError("test_size must be between 0 and 1.")
    indices = np.arange(len(frame))
    labels = frame["label"]
    if mode == "sample":
        return train_test_split(indices, test_size=test_size, random_state=seed, stratify=labels)
    if mode != "source":
        raise ValueError("Evaluation mode must be source or sample.")
    counts = frame.groupby("label")["source"].nunique()
    if (counts < 2).any():
        raise ValueError(
            "Source-held-out evaluation needs at least two independent sources per label. "
            "Collect more AI/human sources, or explicitly use --split sample "
            "for a limited baseline."
        )
    splitter = GroupShuffleSplit(n_splits=128, test_size=test_size, random_state=seed)
    for train, test in splitter.split(indices, labels, groups=frame["source"]):
        if labels.iloc[train].nunique() == 2 and labels.iloc[test].nunique() == 2:
            return train, test
    raise ValueError("Could not form source-disjoint train/test sets containing both labels.")


def validation_folds(frame: pd.DataFrame, mode: str, seed: int = 42):
    """Use only training rows for CV; require both labels in every fold."""
    labels = frame["label"]
    if mode == "source":
        count = int(frame.groupby("label")["source"].nunique().min())
        splitter = StratifiedGroupKFold(
            n_splits=max(2, min(5, count)), shuffle=True, random_state=seed
        )
        if count < 2:
            raise ValueError("Source-held-out CV needs two training sources per label.")
        folds = list(splitter.split(frame, labels, frame["source"]))
    elif mode == "sample":
        count = int(labels.value_counts().min())
        if count < 2:
            raise ValueError("Cross-validation needs two training samples per label.")
        splitter = StratifiedKFold(n_splits=min(5, count), shuffle=True, random_state=seed)
        folds = list(splitter.split(frame, labels))
    else:
        raise ValueError("Evaluation mode must be source or sample.")
    if any(
        labels.iloc[train].nunique() != 2 or labels.iloc[test].nunique() != 2
        for train, test in folds
    ):
        raise ValueError(
            "Every CV fold must contain both labels. Collect more independent sources."
        )
    return folds
