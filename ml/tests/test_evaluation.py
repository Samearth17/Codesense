"""Evaluation must not learn provenance or count duplicated snippets as unseen data."""

import hashlib

import numpy as np
import pandas as pd
import pytest
from evaluation.splitting import prepare_dataset, split_dataset, validation_folds


def dataset(sources=6, samples=8):
    return pd.DataFrame(
        [
            {
                "metric": index,
                "label": label,
                "source": f"{label}/{source}",
                "sample_sha256": hashlib.sha256(f"{label}/{source}/{index}".encode()).hexdigest(),
            }
            for label in ("human", "ai")
            for source in range(sources)
            for index in range(samples)
        ]
    )


def test_metadata_is_excluded_and_content_duplicates_are_removed():
    frame = dataset()
    frame = pd.concat([frame, frame.iloc[:3].assign(source="mirror")])
    clean, features = prepare_dataset(frame)
    assert features == ["metric"]
    assert len(clean) == 96
    train, test = split_dataset(clean, "sample")
    assert set(clean.iloc[train].sample_sha256).isdisjoint(clean.iloc[test].sample_sha256)


def test_conflicting_duplicate_labels_are_rejected():
    frame = dataset()
    frame.loc[frame.index[-1], "sample_sha256"] = frame.iloc[0].sample_sha256
    with pytest.raises(ValueError, match="conflicting"):
        prepare_dataset(frame)


def test_legacy_features_require_regeneration():
    with pytest.raises(ValueError, match="extract_features"):
        prepare_dataset(pd.DataFrame({"metric": [1], "label": ["ai"]}))


def test_single_ai_source_cannot_claim_source_held_out_accuracy():
    frame = dataset()
    frame.loc[frame.label == "ai", "source"] = "one-generator-dataset"
    with pytest.raises(ValueError, match="two independent sources"):
        split_dataset(frame, "source")
    train, test = split_dataset(frame, "sample")
    assert len(train) + len(test) == len(frame)


def test_source_split_and_cv_keep_sources_disjoint_and_both_labels_present():
    clean, _ = prepare_dataset(dataset())
    train, test = split_dataset(clean, "source")
    again_train, again_test = split_dataset(clean, "source")
    np.testing.assert_array_equal(train, again_train)
    np.testing.assert_array_equal(test, again_test)
    assert set(clean.iloc[train].source).isdisjoint(clean.iloc[test].source)
    assert clean.iloc[train].label.nunique() == clean.iloc[test].label.nunique() == 2
    training = clean.iloc[train].reset_index(drop=True)
    for fit, validation in validation_folds(training, "source"):
        assert set(training.iloc[fit].source).isdisjoint(training.iloc[validation].source)
        assert training.iloc[fit].label.nunique() == training.iloc[validation].label.nunique() == 2


@pytest.mark.parametrize("value", [float("nan"), float("inf"), "not-a-number"])
def test_invalid_feature_values_are_rejected(value):
    frame = dataset().astype({"metric": "object"})
    frame.loc[0, "metric"] = value
    with pytest.raises(ValueError):
        prepare_dataset(frame)


def test_cross_validation_rejects_too_few_sources():
    with pytest.raises(ValueError, match="two training sources"):
        validation_folds(dataset(sources=1), "source")
