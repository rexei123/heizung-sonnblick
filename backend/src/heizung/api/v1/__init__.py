"""Aggregator fuer alle v1-Router."""

from fastapi import APIRouter

from heizung.api.v1.analyse import router as analyse_router
from heizung.api.v1.auth import router as auth_router
from heizung.api.v1.dashboard import router as dashboard_router
from heizung.api.v1.devices import router as devices_router
from heizung.api.v1.global_config import router as global_config_router
from heizung.api.v1.heating_zones import router as heating_zones_router
from heizung.api.v1.integrations import router as integrations_router
from heizung.api.v1.occupancies import router as occupancies_router
from heizung.api.v1.overrides import router as overrides_router
from heizung.api.v1.relays import router as relays_router
from heizung.api.v1.room_types import router as room_types_router
from heizung.api.v1.rooms import router as rooms_router
from heizung.api.v1.rule_configs import router as rule_configs_router
from heizung.api.v1.scenarios import router as scenarios_router
from heizung.api.v1.users import router as users_router

router = APIRouter(prefix="/api/v1")
router.include_router(auth_router)
router.include_router(users_router)
router.include_router(devices_router)
router.include_router(relays_router)
router.include_router(room_types_router)
router.include_router(rooms_router)
router.include_router(heating_zones_router)
router.include_router(occupancies_router)
router.include_router(global_config_router)
router.include_router(rule_configs_router)
router.include_router(scenarios_router)
router.include_router(overrides_router)
router.include_router(dashboard_router)
router.include_router(integrations_router)
router.include_router(analyse_router)

__all__ = ["router"]
