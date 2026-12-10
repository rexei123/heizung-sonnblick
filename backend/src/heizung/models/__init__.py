"""SQLAlchemy-ORM-Modelle für die Heizungssteuerung.

Alle Modelle werden hier re-exportiert, damit Alembic sie über
``import heizung.models`` in einer Zeile aufsammeln kann.
"""

from heizung.models.auffaelligkeit import AuffaelligkeitenStand, AuffaelligkeitWeggeklickt
from heizung.models.business_audit import BusinessAudit
from heizung.models.config_audit import ConfigAudit
from heizung.models.control_command import ControlCommand
from heizung.models.device import Device
from heizung.models.enums import (
    CommandReason,
    DeviceKind,
    DeviceVendor,
    EventLogLayer,
    HeatingZoneKind,
    OccupancySource,
    Orientation,
    OverrideSource,
    RoomStatus,
    RuleConfigScope,
    ScenarioScope,
    UserRole,
    WatchdogStrategy,
)
from heizung.models.event_log import EventLog
from heizung.models.global_config import GlobalConfig
from heizung.models.heating_zone import HeatingZone
from heizung.models.manual_override import ManualOverride
from heizung.models.occupancy import Occupancy
from heizung.models.relay_reading import RelayReading
from heizung.models.room import Room
from heizung.models.room_type import RoomType
from heizung.models.rule_config import RuleConfig
from heizung.models.scenario import Scenario
from heizung.models.scenario_assignment import ScenarioAssignment
from heizung.models.season import Season
from heizung.models.sensor_reading import SensorReading
from heizung.models.tagesplan import TagesplanFenster
from heizung.models.user import User
from heizung.models.weather import (
    WeatherForecast,
    WeatherObservation,
)

__all__ = [
    "AuffaelligkeitWeggeklickt",
    "AuffaelligkeitenStand",
    "BusinessAudit",
    "CommandReason",
    "ConfigAudit",
    "ControlCommand",
    "Device",
    "DeviceKind",
    "DeviceVendor",
    "EventLog",
    "EventLogLayer",
    "GlobalConfig",
    "HeatingZone",
    "HeatingZoneKind",
    "ManualOverride",
    "Occupancy",
    "OccupancySource",
    "Orientation",
    "OverrideSource",
    "RelayReading",
    "Room",
    "RoomStatus",
    "RoomType",
    "RuleConfig",
    "RuleConfigScope",
    "Scenario",
    "ScenarioAssignment",
    "ScenarioScope",
    "Season",
    "SensorReading",
    "TagesplanFenster",
    "User",
    "WeatherForecast",
    "WeatherObservation",
    "UserRole",
    "WatchdogStrategy",
]
