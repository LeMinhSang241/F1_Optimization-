"""Module tyre_model của Thành viên 1."""
from .pirelli_physics import PirelliPhysicsTyreModel, THERMAL_COEFFICIENTS


def __getattr__(name):
    if name == 'RealValuedGATyreEnsemble':
        from .rcga_ensemble import RealValuedGATyreEnsemble
        return RealValuedGATyreEnsemble
    raise AttributeError(name)

__all__ = ['PirelliPhysicsTyreModel', 'THERMAL_COEFFICIENTS', 'RealValuedGATyreEnsemble']
