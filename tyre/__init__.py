"""Public TV3 API with lazy imports: numerical use never loads plotting/ML."""

from importlib import import_module

_MODULES = {
    "calculate_metrics": "metrics", "WLSFitter": "fitter", "isolate_response_variable": "fitter",
    **{name: "derivatives" for name in (
        "marginal_degradation", "degradation_acceleration", "discrete_step_jump",
        "closed_form_stint_degradation", "closed_form_stint_lap_time", "fix_total_laps")},
    **{name: "thermal" for name in (
        "adjust_degradation_parameters", "plot_temperature_sensitivity", "THERMAL_COEFFICIENTS")},
    "RaceSimulator": "simulator",
}


def __getattr__(name):
    if name not in _MODULES:
        raise AttributeError(name)
    value = getattr(import_module(f"tyre.{_MODULES[name]}"), name)
    globals()[name] = value
    return value

__all__ = [
    "calculate_metrics",
    "WLSFitter",
    "isolate_response_variable",
    "marginal_degradation",
    "degradation_acceleration",
    "discrete_step_jump",
    "closed_form_stint_degradation",
    "closed_form_stint_lap_time",
    "fix_total_laps",
    "adjust_degradation_parameters",
    "plot_temperature_sensitivity",
    "THERMAL_COEFFICIENTS",
    "RaceSimulator"
]
