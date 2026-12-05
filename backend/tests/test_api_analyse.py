"""API-Tests des Reiters „Analyse" (05.12.2026).

Geprueft wird, was die Oberflaeche braucht und was sie **nicht** bekommen
darf:

* ohne Anmeldung 401, mit Mitarbeiter-Anmeldung 200 — die Analyse ist
  nicht admin-only (die Tipps-Kachel aus Spezifikation D wird es sein),
* die Antwort traegt die Einheit des Index **und** sie heisst nicht kWh,
* die Fenstergrenzen liegen auf Ortszeit-Tagen und ``7d`` ist kuerzer als
  ``30d``,
* die CSV kommt mit Semikolon, Dezimalkomma und BOM,
* ohne genug Wetterdaten steht ``signatur: null`` **und** ein Stand, der
  sagt warum.

Skip lokal ohne ``DATABASE_URL`` (CI hat Postgres).
"""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from alembic.config import Config
from httpx import ASGITransport
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from alembic import command
from heizung.auth.password import hash_password
from heizung.auth.rate_limit import limiter
from heizung.config import get_settings
from heizung.db import get_session
from heizung.main import app
from heizung.models.enums import UserRole
from heizung.models.user import User

DATABASE_URL = os.environ.get("DATABASE_URL")
SKIP_REASON = "DATABASE_URL nicht gesetzt - API-Tests brauchen Test-DB"

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _auth_test_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("ALLOW_DEFAULT_SECRETS", "1")
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _reset_limiter() -> Iterator[None]:
    limiter.reset()
    yield
    limiter.reset()


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _migrate_db() -> None:
    if not DATABASE_URL:
        return
    backend_root = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", DATABASE_URL)
    await asyncio.to_thread(command.upgrade, cfg, "head")


@pytest_asyncio.fixture
async def setup_engine() -> AsyncIterator[AsyncEngine]:
    if not DATABASE_URL:
        pytest.skip(SKIP_REASON)
    engine = create_async_engine(DATABASE_URL)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def http_client(setup_engine: AsyncEngine) -> AsyncIterator[httpx.AsyncClient]:
    sessionmaker = async_sessionmaker(setup_engine, expire_on_commit=False)

    async def _override_get_session() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = _override_get_session
    try:
        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def users(setup_engine: AsyncEngine) -> AsyncIterator[dict[str, str]]:
    sessionmaker = async_sessionmaker(setup_engine, expire_on_commit=False)
    suffix = uuid.uuid4().hex[:8]
    admin = f"an-admin-{suffix}@test.example.com"
    mitarbeiter = f"an-emp-{suffix}@test.example.com"
    pw = "AnalysePassword12345!"
    async with sessionmaker() as session:
        session.add_all(
            [
                User(
                    email=mail,
                    password_hash=hash_password(pw),
                    role=rolle,
                    is_active=True,
                    must_change_password=False,
                )
                for mail, rolle in ((admin, UserRole.ADMIN), (mitarbeiter, UserRole.MITARBEITER))
            ]
        )
        await session.commit()
    try:
        yield {"admin": admin, "mitarbeiter": mitarbeiter, "password": pw}
    finally:
        async with sessionmaker() as session:
            await session.execute(
                text('DELETE FROM "user" WHERE email LIKE :p'),
                {"p": f"%-{suffix}@test.example.com"},
            )
            await session.commit()


async def _login(client: httpx.AsyncClient, email: str, password: str) -> None:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text


# ---------------------------------------------------------------------------
# Zugang
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("pfad", ["/api/v1/analyse/haus", "/api/v1/analyse/wetter-energie"])
async def test_ohne_anmeldung_401(http_client: httpx.AsyncClient, pfad: str) -> None:
    http_client.cookies.clear()
    resp = await http_client.get(pfad)
    assert resp.status_code == 401


async def test_mitarbeiter_darf_die_analyse_sehen(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Nicht admin-only — wer das Haus betreut, darf sehen, wie es laeuft.

    Die Tipps-Kachel aus Spezifikation D ist admin-only; dieser Reiter
    ist es nicht, und das ist eine Entscheidung, die ein Test festhaelt.
    """
    await _login(http_client, users["mitarbeiter"], users["password"])
    for pfad in ("/api/v1/analyse/haus", "/api/v1/analyse/wetter-energie"):
        resp = await http_client.get(pfad)
        assert resp.status_code == 200, resp.text


# ---------------------------------------------------------------------------
# Antwortform
# ---------------------------------------------------------------------------


async def test_die_einheit_steht_in_der_antwort_und_heisst_nicht_kwh(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Die Oberflaeche tippt die Einheit nicht — sonst kann sie kWh heissen.

    Die Spezifikation nennt das unter „Risiken": der Index ist kein
    Verbrauch, und eine getippte Einheit wandert mit dem ersten
    Copy-and-paste in die falsche Spalte.
    """
    await _login(http_client, users["admin"], users["password"])
    body = (await http_client.get("/api/v1/analyse/haus")).json()

    assert body["index_einheit"] == "Ventilstunden-%"
    assert "kWh" not in body["index_einheit"]


async def test_das_fenster_folgt_dem_bereich(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """``7d`` ist kuerzer als ``30d``, und beide enden heute.

    Das Ende ist der **laufende** Tag: eine Analyse, die den heutigen Tag
    weglaesst, beantwortet die Frage „wie laeuft es" mit dem Stand von
    gestern.
    """
    await _login(http_client, users["admin"], users["password"])
    sieben = (await http_client.get("/api/v1/analyse/haus?range=7d")).json()
    dreissig = (await http_client.get("/api/v1/analyse/haus?range=30d")).json()

    assert sieben["von"] > dreissig["von"]
    assert sieben["bis"] == dreissig["bis"]
    assert len(sieben["tage"]) <= 8, "sieben Tage plus der laufende"


async def test_ein_unbekanntes_fenster_wird_abgewiesen(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """``range=alles`` ist kein Fenster — 422 und nicht stillschweigend 7d.

    Ein Standardwert fuer einen falschen Parameter waere eine Antwort, die
    eine andere Frage beantwortet als die gestellte.
    """
    await _login(http_client, users["admin"], users["password"])
    resp = await http_client.get("/api/v1/analyse/haus?range=alles")
    assert resp.status_code == 422


async def test_der_wetterstand_sagt_warum_die_signatur_fehlt(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Ohne genug Tage: ``signatur: null`` **und** ein Stand mit Zahlen.

    Ein leeres Diagramm ohne Erklaerung ist der Fehler aus Paragraph 5.76
    — die Wirkung muss sichtbar sein, nicht nur abwesend.
    """
    await _login(http_client, users["admin"], users["password"])
    body = (await http_client.get("/api/v1/analyse/wetter-energie")).json()

    stand = body["stand"]
    assert stand["station_id"]
    assert stand["min_tage"] >= 1
    assert stand["reicht"] == (stand["tage"] >= stand["min_tage"])
    if not stand["reicht"]:
        assert body["signatur"] is None
    assert body["quelle"].startswith("Datenquelle: GeoSphere Austria")


# ---------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------


async def test_die_csv_kommt_mit_semikolon_bom_und_zone(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Semikolon, BOM, Dezimalkomma, Ortszeit — die Spezifikation B1.

    Das BOM ist nicht Zierde: ohne es liest Excel die Datei als
    Windows-1252, und aus „Aussen" wird Kauderwelsch. Der Punkt als
    Dezimaltrenner wuerde in der deutschen Tabellenkalkulation aus 21,3
    einen Text machen.
    """
    await _login(http_client, users["admin"], users["password"])
    resp = await http_client.get("/api/v1/analyse/haus.csv?range=7d")

    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/csv")
    assert "attachment" in resp.headers["content-disposition"]
    assert "analyse-haus-7d.csv" in resp.headers["content-disposition"]
    text_inhalt = resp.content.decode("utf-8")
    assert text_inhalt.startswith("﻿"), "ohne BOM liest Excel die Datei falsch"
    kopf = text_inhalt.lstrip("﻿").splitlines()[0]
    assert kopf.count(";") >= 10, "Semikolon als Trenner"
    assert "Tag (Ortszeit)" in kopf
    assert "Zeitzone" in kopf
    assert "Ventilstunden-%" in kopf
    assert "kWh" in kopf, "die Panel-Spalte ist eine echte kWh-Spalte"
    assert "Heizbedarf-Index (kWh" not in kopf, "der Index ist nie kWh"
