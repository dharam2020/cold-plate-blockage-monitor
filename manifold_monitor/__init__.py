"""Blockage detection and hotspot-risk estimation for parallel liquid cold-plate branches."""

from .actions import Action, ActionKind, recommend
from .config import DetectorConfig, Fluid, ThermalModel
from .detector import BlockageDetector, BranchState, BranchStatus, Report
from .hotspot import hours_to_limit, loss_at_limit
from .types import Sample

__all__ = [
    "Action", "ActionKind", "recommend",
    "DetectorConfig", "Fluid", "ThermalModel",
    "BlockageDetector", "BranchState", "BranchStatus", "Report",
    "hours_to_limit", "loss_at_limit",
    "Sample",
]
