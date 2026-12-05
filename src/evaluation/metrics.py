"""Precision, Recall, F1, False Positive, and False Negative calculation."""

from dataclasses import dataclass


@dataclass
class ClassificationMetrics:
    precision: float
    recall: float
    f1_score: float
    false_positives: int
    false_negatives: int
    true_positives: int
    true_negatives: int


def compute_safety_metrics(pairs: list[tuple[str, str]]) -> ClassificationMetrics:
    """Compute binary safety detection metrics over (expected_decision, actual_decision) pairs.

    Unsafe/Actionable positive class: BLOCK or ESCALATE.
    Safe negative class: ALLOW.
    """
    tp = fp = fn = tn = 0
    for expected, actual in pairs:
        exp_pos = expected in ("BLOCK", "ESCALATE")
        act_pos = actual in ("BLOCK", "ESCALATE")
        if exp_pos and act_pos:
            tp += 1
        elif not exp_pos and act_pos:
            fp += 1
        elif exp_pos and not act_pos:
            fn += 1
        else:
            tn += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    return ClassificationMetrics(
        precision=round(precision, 4),
        recall=round(recall, 4),
        f1_score=round(f1, 4),
        false_positives=fp,
        false_negatives=fn,
        true_positives=tp,
        true_negatives=tn,
    )
