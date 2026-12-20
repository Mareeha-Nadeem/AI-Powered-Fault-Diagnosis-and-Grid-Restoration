"""Metrics for held-out simulated faults and validated restoration outcomes."""


def classification_metrics(actual: list[str], predicted: list[str]) -> dict:
    """Return accuracy plus per-class and macro precision/recall/F1."""
    if len(actual) != len(predicted):
        raise ValueError("Actual and predicted labels must have equal length")
    if not actual:
        raise ValueError("At least one labelled example is required")
    labels = sorted(set(actual) | set(predicted))
    per_class = {}
    f1_values = []
    for label in labels:
        true_positive = sum(a == label and p == label for a, p in zip(actual, predicted))
        false_positive = sum(a != label and p == label for a, p in zip(actual, predicted))
        false_negative = sum(a == label and p != label for a, p in zip(actual, predicted))
        precision = true_positive / (true_positive + false_positive) if (
            true_positive + false_positive
        ) else 0.0
        recall = true_positive / (true_positive + false_negative) if (
            true_positive + false_negative
        ) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": sum(value == label for value in actual),
        }
        f1_values.append(f1)
    accuracy = sum(a == p for a, p in zip(actual, predicted)) / len(actual)
    return {
        "accuracy": round(accuracy, 4),
        "macro_f1": round(sum(f1_values) / len(f1_values), 4),
        "per_class": per_class,
        "sample_count": len(actual),
    }


def detection_metrics(expected: list[bool], observed: list[bool]) -> dict:
    """Return event-level binary detection precision, recall and F1."""
    if len(expected) != len(observed):
        raise ValueError("Expected and observed detection labels must have equal length")
    if not expected:
        raise ValueError("At least one labelled event is required")
    binary = classification_metrics(
        ["fault" if value else "normal" for value in expected],
        ["fault" if value else "normal" for value in observed],
    )
    fault_scores = binary["per_class"]["fault"]
    return {
        "precision": fault_scores["precision"],
        "recall": fault_scores["recall"],
        "f1": fault_scores["f1"],
        "accuracy": binary["accuracy"],
        "sample_count": binary["sample_count"],
    }


def event_evaluation(event: dict, workflow: dict,
                     restored_measurements: dict | None = None) -> dict:
    """Compare outputs with isolated ground truth after the agent run has completed."""
    truth = event["ground_truth"]
    fault_type = truth["fault_type"]
    expected_detection = {
        "line_outage": "unexpected_line_outage",
        "transformer_overload": "transformer_overload",
        "feeder_breaker_trip": "unexpected_switch_open",
    }.get(fault_type)
    alerts = event.get("alerts", [])
    detection_found = any(
        alert["event_type"] == expected_detection
        and alert["affected_component"] == truth["faulted_element"]
        for alert in alerts
    ) if expected_detection else False

    diagnosis = workflow.get("diagnosis", {}).get("output", {})
    diagnosis_text = str(diagnosis.get("diagnosis", "")).lower()
    diagnosis_class = (
        "line_outage" if "line" in diagnosis_text and "outage" in diagnosis_text
        else "transformer_overload" if "transformer" in diagnosis_text
        and "overload" in diagnosis_text
        else "feeder_breaker_trip" if "trip" in diagnosis_text and (
            "breaker" in diagnosis_text or "switch" in diagnosis_text
        )
        else "unknown"
    )
    location = diagnosis.get("suspected_component")

    result = {
        "fault_detection_correct": detection_found,
        "diagnosis_correct": diagnosis_class == fault_type,
        "fault_localization_correct": location == truth["faulted_element"],
    }
    if restored_measurements is not None:
        interrupted = event["measurements"].get("unsupplied_loads", [])
        load_mw = event["measurements"].get("load_p_mw", {})
        interrupted_mw = sum(load_mw.get(load_id, 0.0) for load_id in interrupted)
        remaining_unsupplied = set(restored_measurements.get("unsupplied_loads", []))
        restored_mw = sum(
            load_mw.get(load_id, 0.0)
            for load_id in interrupted if load_id not in remaining_unsupplied
        )
        result["restoration"] = {
            "interrupted_load_mw": round(interrupted_mw, 6),
            "restored_load_mw": round(restored_mw, 6),
            "load_restoration_percent": round(
                100 * restored_mw / interrupted_mw, 2
            ) if interrupted_mw else None,
            "validation_violation_count": len(
                workflow.get("validation", {}).get("violations", [])
            ),
            "restoration_time_steps": workflow.get("restoration_time_steps"),
        }
    return result
