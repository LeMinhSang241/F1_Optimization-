"""Shared validation and analytical accounting; no multi-car physics is implied."""

from dataclasses import asdict
import math
from typing import Protocol

from ..config import configuration_hash
from ..models.tyre import AnalyticalTyreModel
from ..schemas import COMPOUNDS, RuleConfig, finite_number, integer


class StrategyEvaluator(Protocol):
    total_laps: int
    rules: RuleConfig

    def evaluate_strategy(self, strategy, detailed=False): ...


def validate_strategy(strategy, rules: RuleConfig, total_laps: int, safe_limits: dict) -> dict:
    """Malformed inputs raise; well-formed but infeasible plans get explicit violations."""
    if not isinstance(strategy, (list, tuple)) or not strategy:
        raise ValueError("strategy must be a nonempty sequence of (compound, positive integer laps)")
    normalized = []
    for index, stint in enumerate(strategy):
        if not isinstance(stint, (list, tuple)) or len(stint) != 2:
            raise ValueError(f"stint {index + 1} must be (compound, laps)")
        compound, length = stint
        if not isinstance(compound, str) or compound not in COMPOUNDS:
            raise ValueError(f"unknown compound {compound!r}")
        normalized.append((compound, integer("stint length", length, 1)))
    stops = len(normalized) - 1
    violations = []
    penalty = 0.0
    lap_sum = sum(length for _, length in normalized)
    if lap_sum != total_laps:
        violations.append("lap_count_mismatch")
        penalty += abs(lap_sum - total_laps) * rules.lap_mismatch_penalty
    fia_valid = len({c for c, _ in normalized}) >= rules.min_compounds
    if not fia_valid:
        violations.append("insufficient_compounds")
        penalty += rules.fia_penalty
    for condition, name in (
        (not rules.min_stops <= stops <= rules.max_stops, "stop_count"),
        (any(length < rules.min_stint_length for _, length in normalized), "short_stint"),
        (not rules.allow_same_compound and any(a[0] == b[0] for a, b in zip(normalized, normalized[1:])),
         "same_compound_change"),
    ):
        if condition:
            violations.append(name)
            penalty += rules.constraint_penalty
    cliff_penalty = sum(rules.cliff_penalty(length, safe_limits[c]) for c, length in normalized)
    over_cliff = any(length > safe_limits[c] for c, length in normalized)
    if over_cliff and rules.cliff_mode == "hard":
        violations.append("hard_cliff_limit")
        penalty += rules.constraint_penalty
    return {"strategy": normalized, "violations": violations, "is_valid": not violations,
            "is_valid_fia": fia_valid, "constraint_penalty": penalty,
            "cliff_penalty": cliff_penalty, "over_cliff": over_cliff}


class AnalyticalEvaluator:
    capabilities = {"model": "analytical", "interactions": False, "exact_reference_available": True}

    def __init__(self, total_laps=None, pit_loss=None, tyre_model=None,
                 traffic_penalty=0.0, *, rules=None):
        self.tyre_model = tyre_model if tyre_model is not None else AnalyticalTyreModel()
        self.total_laps = integer("total_laps", getattr(self.tyre_model, "total_laps", 53) if total_laps is None else total_laps, 1)
        self.pit_loss = finite_number("pit_loss", getattr(self.tyre_model, "pit_loss", 23.2) if pit_loss is None else pit_loss, 0)
        self.traffic_penalty = finite_number("traffic_penalty", traffic_penalty, 0)
        self.rules = rules if rules is not None else RuleConfig()
        if not isinstance(self.rules, RuleConfig):
            raise ValueError("rules must be a RuleConfig")

    @property
    def safe_limits(self):
        return getattr(self.tyre_model, "safe_limits", {"Soft": 22, "Medium": 35, "Hard": 48})

    def snapshot(self):
        model_snapshot = self.tyre_model.snapshot() if hasattr(self.tyre_model, "snapshot") else {
            "class": type(self.tyre_model).__name__, "provenance": "legacy_unverified"}
        return {"model": model_snapshot, "total_laps": self.total_laps, "pit_loss": self.pit_loss,
                "traffic_penalty": self.traffic_penalty, "rules": asdict(self.rules)}

    @property
    def configuration_hash(self):
        return configuration_hash(self.snapshot())

    def stint_time(self, compound, length, start_lap, initial_age=0):
        if hasattr(self.tyre_model, "closed_form_stint_lap_time") and initial_age == 0:
            return self.tyre_model.closed_form_stint_lap_time(
                compound, length, start_lap, total_laps=self.total_laps)
        return sum(self.tyre_model.predict_lap_time(compound, initial_age + offset + 1,
                   start_lap + offset, total_laps=self.total_laps) for offset in range(length))

    def evaluate_strategy(self, strategy, detailed=False, *, pit_loss_overrides=None):
        report = validate_strategy(strategy, self.rules, self.total_laps, self.safe_limits)
        strategy = report["strategy"]
        overrides = {} if pit_loss_overrides is None else dict(pit_loss_overrides)
        for lap, cost in overrides.items():
            integer("pit override lap", lap, 1)
            if lap >= self.total_laps:
                raise ValueError("pit override must be before the finish")
            finite_number("pit override loss", cost, 0)
        running_time = 0.0
        pit_time = 0.0
        traffic_time = 0.0
        lap_times, lap_records, stint_records = [], [], []
        current_lap = 1
        cumulative = 0.0
        for index, (compound, length) in enumerate(strategy):
            start = current_lap
            stint_total = 0.0 if detailed else self.stint_time(compound, length, current_lap)
            end_lap = start + length - 1
            pit = overrides.get(end_lap, self.pit_loss) if index < len(strategy) - 1 else 0.0
            traffic = self.traffic_penalty if index < len(strategy) - 1 else 0.0
            pit_time += pit
            traffic_time += traffic
            if detailed:
                for age in range(1, length + 1):
                    value = float(self.tyre_model.predict_lap_time(
                        compound, age, current_lap, total_laps=self.total_laps))
                    if not math.isfinite(value) or value <= 0:
                        raise ValueError("model produced a nonpositive or non-finite lap time")
                    stint_total += value
                    lap_times.append(value)
                    lap_pit = pit if age == length else 0.0
                    lap_traffic = traffic if age == length else 0.0
                    cumulative += value + lap_pit + lap_traffic
                    lap_records.append({"lap": current_lap, "stint": index + 1, "compound": compound,
                                        "tyre_age": age, "running_time": value,
                                        "pit_loss": lap_pit, "traffic_loss": lap_traffic,
                                        "elapsed_time": cumulative})
                    current_lap += 1
            else:
                current_lap += length
            if not math.isfinite(stint_total) or stint_total <= 0:
                raise ValueError("model produced a nonpositive or non-finite stint time")
            running_time += stint_total
            stint_records.append({"stint": index + 1, "compound": compound, "start_lap": start,
                                  "end_lap": end_lap, "length": length, "running_time": stint_total,
                                  "pit_loss": pit, "traffic_loss": traffic})
        race_time = running_time + pit_time + traffic_time
        penalty = report["constraint_penalty"] + report["cliff_penalty"]
        score = race_time + penalty
        if not math.isfinite(score):
            raise ValueError("model produced a non-finite strategy score")
        details = {
            # Compatibility: pure_race_time historically included pit and traffic, but not penalties.
            "pure_race_time": race_time, "race_time": race_time, "running_time": running_time,
            "pit_time_loss": pit_time, "traffic_loss": traffic_time, "penalty": penalty,
            "constraint_penalty": report["constraint_penalty"], "cliff_penalty": report["cliff_penalty"],
            "num_stops": len(strategy) - 1, "compounds_used": sorted({c for c, _ in strategy}),
            "is_valid_fia": report["is_valid_fia"], "is_valid": report["is_valid"],
            "violations": report["violations"], "over_cliff": report["over_cliff"],
            "objective_value": score, "lap_times": lap_times, "lap_records": lap_records,
            "stint_records": stint_records if detailed else [], "model_mode": "analytical",
        }
        return score, details