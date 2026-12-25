"""Built-in measures. Importing this package registers them."""

from vision.measures import (
    camera_health,
    people_in_zone,
    people_missing_ppe,
    people_still_in_zone,
    things_in_zone,
)
from vision.measures.base import Measure, MeasureInput, UnknownMeasureError, get_measure

__all__ = [
    "Measure",
    "MeasureInput",
    "UnknownMeasureError",
    "camera_health",
    "get_measure",
    "people_in_zone",
    "people_missing_ppe",
    "people_still_in_zone",
    "things_in_zone",
]
