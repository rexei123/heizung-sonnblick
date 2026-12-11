"""Dashboard-KPI-API (Sprint 14c).

    GET /api/v1/dashboard/kpi  -> DashboardKpiRead

Liefert die Uebersichts-Kacheln der Startseite ``/`` in einem Request.
**Ohne Zahl im Satz**: hier stand „die 6 Kacheln", seit Sprint 14c, und
es sind inzwischen dreizehn. Eine Zahl an dieser Stelle ist eine Aussage
ueber den heutigen Stand und verfaellt bei der naechsten Kachel
(Paragraph 5.77).
Read-only, ``require_user`` (Admin + Mitarbeiter). Die Aggregate leben in
``services.dashboard_aggregates`` (eine Funktion pro KPI).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from heizung.auth.dependencies import require_user
from heizung.config import get_settings
from heizung.db import get_session
from heizung.models.user import User
from heizung.schemas.dashboard import DashboardKpiRead
from heizung.services import dashboard_aggregates as agg
from heizung.services import (
    engine_waechter,
    funkempfang,
    plattenplatz,
    relais_zone_melder,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get(
    "/kpi",
    response_model=DashboardKpiRead,
    summary="Hotel-KPIs fuer die Kacheln des Dashboards",
)
async def get_dashboard_kpi(
    _user: User = Depends(require_user),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> DashboardKpiRead:
    settings = get_settings()
    funk = await funkempfang.lies_funkempfang(
        session,
        gruen_max_min=settings.funkempfang_gruen_max_min,
        gelb_max_min=settings.funkempfang_gelb_max_min,
    )
    # 13.11.2026: dieselbe Quelle wie der Alarm-Task
    # (``tasks/funk_tasks.pruefe_relais_zone``). Kachel und Mail aus
    # einer Funktion — zwei Ableitungen derselben Aussage koennten
    # auseinanderlaufen, und dann findet jemand eine stille Kachel zu
    # einer Mail (Paragraph 5.53, dieselbe Haltung wie bei
    # ``funkempfang``).
    relais_zonen = await relais_zone_melder.lies_relais_zonen(
        session, grenze_min=settings.relais_zone_stumm_min
    )
    stumme = [z for z in relais_zonen if z.stumm]
    alter_werte = [z.alter_min for z in stumme if z.alter_min is not None]

    # Ein Syscall, keine Abfrage — und derselbe Helfer, den der
    # stuendliche Waechter benutzt. Zwei Rechnungen fuer dieselbe Zahl
    # waeren zwei Wahrheiten, und dann steht auf der Kachel etwas anderes
    # als in der Mail (Paragraph 5.53).
    platte = plattenplatz.lies_plattenstand(grenze_prozent=settings.platte_warn_prozent)

    # Dieselbe Quelle wie der Alarm-Task
    # (``tasks/waechter_tasks.pruefe_engine_stille``) und dieselben
    # Fristen. Zwei Ableitungen derselben Aussage koennten auseinander
    # laufen, und dann steht auf der Kachel etwas anderes als in der Mail
    # (Paragraph 5.53).
    engine_lage = await engine_waechter.lage(session, grenze_k=settings.engine_waechter_grenze_k)

    rooms_occupied, rooms_total = await agg.count_rooms_occupied(session)
    devices_online, devices_assigned = await agg.count_devices_online(session)
    valve_check, room_too_warm = await agg.count_valve_alerts(session)
    return DashboardKpiRead(
        rooms_occupied=rooms_occupied,
        rooms_total=rooms_total,
        avg_temperature_celsius=await agg.avg_room_temperature(session),
        devices_online=devices_online,
        devices_assigned=devices_assigned,
        devices_pool=await agg.count_devices_pool(session),
        active_overrides=await agg.count_active_overrides(session),
        zones_window_open=await agg.count_zones_window_open(session),
        last_engine_tick=await agg.last_engine_tick(session),
        battery_low_count=await agg.count_battery_low(session),
        funkempfang_stufe=funk.stufe,
        funkempfang_letzte_meldung=funk.letzte_meldung,
        funkempfang_alter_min=funk.alter_min,
        funkempfang_meldungen_10min=funk.meldungen_zaehlfenster,
        fenstererkennung_aktiv=await agg.fenstererkennung_bestaetigt(session),
        befehle_nicht_angenommen=await agg.count_befehle_nicht_angenommen(session),
        valve_check_count=valve_check,
        room_too_warm_count=room_too_warm,
        relais_zonen_stumm=len(stumme),
        relais_zonen_stille_min=max(alter_werte) if alter_werte else None,
        platte_prozent=platte.prozent,
        platte_frei_gb=platte.frei_gb,
        platte_warnt=platte.warnt,
        engine_abweichende_geraete=len(engine_lage.abweichend),
        engine_geraete_ohne_befehl=len(
            engine_lage.geraete_alarm(grenze_min=settings.engine_waechter_geraet_min)
        ),
        engine_stille_min=engine_lage.hausweit_stille_min,
        engine_warnt=engine_lage.hausweiter_alarm(grenze_min=settings.engine_waechter_hausweit_min),
    )
