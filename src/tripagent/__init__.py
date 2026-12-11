"""A trip-planning agent that cannot finish until automated evaluations pass."""

from .models import TravelPlan, VacationInfo
from .pipeline import TripRun, run_trip

__all__ = ["TravelPlan", "TripRun", "VacationInfo", "run_trip"]
__version__ = "1.0.0"
