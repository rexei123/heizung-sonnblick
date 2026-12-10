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
from datetime import date, timedelta
from decimal import Decimal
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
from heizung.api.v1.analyse import _vorschlag_read
from heizung.auffaelligkeiten import dienst, schnappschuss
from heizung.auffaelligkeiten.basis import Vorschlag, ZielArt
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
async def stand(setup_engine: AsyncEngine) -> AsyncIterator[None]:
    """Ein Schnappschuss in der Datenbank — sonst sagt der Endpunkt „noch keiner".

    Seit dem 09.12.2026 rechnet der Endpunkt nicht mehr selbst: er liest
    den Stand, den der Hintergrund-Auftrag alle dreissig Minuten schreibt
    (``tasks/auffaelligkeiten_tasks``). Ohne diese Fixture ist
    ``stand`` in der Antwort ``null``, und genau das prueft
    ``test_ohne_schnappschuss_wird_gerechnet``.

    Gerechnet wird hier **einmal** mit demselben Aufruf wie im Auftrag.
    Ein von Hand gebautes JSON waere eine zweite Form derselben Daten und
    wuerde eine Formatabweichung nicht finden (Paragraph 5.53).
    """
    sessionmaker = async_sessionmaker(setup_engine, expire_on_commit=False)
    async with sessionmaker() as session:
        ergebnis = await dienst.rechne(session)
        await schnappschuss.schreibe_stand(session, ergebnis, dauer_ms=1)
        await session.commit()
    try:
        yield None
    finally:
        async with sessionmaker() as session:
            await session.execute(text("DELETE FROM auffaelligkeiten_stand"))
            await session.commit()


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
            # FK-sicher: ``business_audit.user_id`` zeigt auf ``user.id``
            # ohne ``ON DELETE``. Seit dem Wegklicken (Spezifikation C)
            # schreiben Tests dieser Datei Audit-Zeilen, und ohne diesen
            # Schritt scheitert das Aufraeumen am Fremdschluessel
            # (Paragraph 5.60: der Test committet, ein Rollback greift
            # nicht).
            await session.execute(
                text(
                    "DELETE FROM business_audit WHERE user_id IN "
                    '(SELECT id FROM "user" WHERE email LIKE :p)'
                ),
                {"p": f"%-{suffix}@test.example.com"},
            )
            # Gebundener Wert und kein Literal: ``:api`` in einer
            # Zeichenkette liest SQLAlchemy als Platzhalter.
            await session.execute(
                text("DELETE FROM auffaelligkeit_weggeklickt WHERE schluessel LIKE :fall"),
                {"fall": "%-test"},
            )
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


@pytest.mark.parametrize(
    "pfad",
    [
        "/api/v1/analyse/haus",
        "/api/v1/analyse/wetter-energie",
        "/api/v1/analyse/vergleich",
        "/api/v1/analyse/ventile",
        "/api/v1/analyse/auffaelligkeiten",
        "/api/v1/analyse/tipps",
    ],
)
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
    for pfad in (
        "/api/v1/analyse/haus",
        "/api/v1/analyse/wetter-energie",
        "/api/v1/analyse/vergleich",
        "/api/v1/analyse/ventile",
        "/api/v1/analyse/auffaelligkeiten",
    ):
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
# Hauptzahl (08.12.2026)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("pfad", ["/api/v1/analyse/haus", "/api/v1/analyse/wetter-energie"])
async def test_die_hauptzahl_steht_in_beiden_unterreitern(
    http_client: httpx.AsyncClient, users: dict[str, str], pfad: str
) -> None:
    """Dieselbe Zahl in Haus und in „Wetter und Energie" — aus derselben Quelle.

    Beide Unterreiter zeigen den Heizbedarf, und bis zum 08.12.2026 war
    das zweimal dieselbe Rohsumme in zwei Kacheln. Jetzt kommt beides aus
    ``_heizbedarf``; der Test haelt fest, dass der Block in **beiden**
    Antworten liegt, damit nicht einer von beiden spaeter eigene Zahlen
    rechnet.
    """
    await _login(http_client, users["admin"], users["password"])
    resp = await http_client.get(f"{pfad}?range=7d")

    assert resp.status_code == 200, resp.text
    heiz = resp.json()["heizbedarf"]
    assert set(heiz) >= {
        "ventil_mittel_pct",
        "ventil_mittel_pct_vorher",
        "veraenderung_pct",
        "volllast_h_je_zimmer_tag",
        "ventilstunden_pct",
        "einordnung_moeglich",
    }


async def test_der_vorzeitraum_liegt_davor_und_ist_gleich_lang(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Sieben Tage gegen die sieben Tage davor, lueckenlos aneinander.

    Gleich lang, weil die Veraenderung sonst keine Aussage ist, und
    unmittelbar davor, weil ein Loch dazwischen die Tage verschwinden
    liesse, die den Unterschied erklaeren. ``bis_vorher`` ist der Tag
    **vor** ``von``: die Grenze ist halboffen, kein Tag zaehlt doppelt.
    """
    await _login(http_client, users["admin"], users["password"])
    body = (await http_client.get("/api/v1/analyse/haus?range=7d")).json()

    heiz = body["heizbedarf"]
    von = date.fromisoformat(heiz["von"])
    bis = date.fromisoformat(heiz["bis"])
    von_v = date.fromisoformat(heiz["von_vorher"])
    bis_v = date.fromisoformat(heiz["bis_vorher"])

    assert (bis - von) == (bis_v - von_v), "gleich lang"
    assert bis_v == von - timedelta(days=1), "unmittelbar davor, ohne Loch und ohne Ueberlappung"


async def test_die_tooltip_zahl_folgt_aus_der_hauptzahl(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """``X h Volllast`` ist die Hauptzahl mal 24 — keine zweite Messung.

    Die Oberflaeche darf diese Zahl nicht selbst rechnen (zwei Wahrheiten,
    Paragraph 5.53), und sie darf auch nicht als Verbrauch gelesen werden:
    sie ist ein Vergleichswert. Dass sie genau aus der Hauptzahl folgt,
    steht deshalb hier und nicht nur im Text der Kachel.

    Ohne Ventildaten ist beides ``None``. Das ist der Normalfall in einer
    frisch migrierten Testdatenbank, und der Test sagt das statt es zu
    verdecken.
    """
    await _login(http_client, users["admin"], users["password"])
    heiz = (await http_client.get("/api/v1/analyse/haus?range=7d")).json()["heizbedarf"]

    pct = heiz["ventil_mittel_pct"]
    volllast = heiz["volllast_h_je_zimmer_tag"]
    if pct is None:
        assert volllast is None, "keine Hauptzahl, keine abgeleitete Zahl"
        return
    erwartet = (Decimal(str(pct)) / Decimal(100) * Decimal(24)).quantize(Decimal("0.1"))
    assert Decimal(str(volllast)) == erwartet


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


# ---------------------------------------------------------------------------
# Vergleich (Unterreiter 3)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("gruppierung", ["etage", "himmelsrichtung", "raumtyp"])
async def test_alle_drei_gruppierungen_antworten(
    http_client: httpx.AsyncClient, users: dict[str, str], gruppierung: str
) -> None:
    """Drei Gruppierungen, und die Antwort sagt, welche es war.

    Die Oberflaeche halt den gewaehlten Knopf aus der Antwort fest und
    nicht aus ihrem eigenen Zustand: sonst zeigt sie bei einer langsamen
    Antwort die Zahlen der einen Gruppierung unter der Beschriftung der
    anderen.
    """
    await _login(http_client, users["admin"], users["password"])
    resp = await http_client.get(f"/api/v1/analyse/vergleich?gruppierung={gruppierung}")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["gruppierung"] == gruppierung
    assert body["index_einheit"] == "Ventilstunden-%"
    for gruppe in body["gruppen"]:
        assert gruppe["bezeichnung"], "jede Gruppe hat eine lesbare Beschriftung"
        # Die Hauptzahl je Gruppe (08.12.2026). Sie darf fehlen — eine
        # Etage ohne belegte Messwerte hat keine —, aber das Feld steht
        # in jeder Zeile, damit die Oberflaeche nicht auf die Rohzahl
        # zurueckfaellt.
        assert "ventil_mittel_pct" in gruppe
        assert gruppe["zimmer_mit_ventil"] <= gruppe["zimmer_mit_daten"]


async def test_eine_unbekannte_gruppierung_wird_abgewiesen(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """``gruppierung=farbe`` ist 422 und nicht stillschweigend „Etage".

    Die Gruppierung geht in eine Spaltenauswahl ein; ein stiller
    Standardwert waere eine Antwort auf eine andere Frage.
    """
    await _login(http_client, users["admin"], users["password"])
    resp = await http_client.get("/api/v1/analyse/vergleich?gruppierung=farbe")
    assert resp.status_code == 422


async def test_der_vorbehalt_reist_mit_der_zahl(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Dass nur belegte Zimmer eingehen, steht **in der Antwort**.

    Eine Fussnote in der Oberflaeche laeuft von der Zahl weg, sobald sich
    die Bedingung aendert (Paragraph 5.77). Der Satz kommt deshalb aus
    derselben Quelle wie die Werte.
    """
    await _login(http_client, users["admin"], users["password"])
    body = (await http_client.get("/api/v1/analyse/vergleich")).json()

    assert "belegt" in body["bedingung"].lower()
    assert "je Zimmer" in body["bedingung"]


# ---------------------------------------------------------------------------
# Ventile (Unterreiter 4)
# ---------------------------------------------------------------------------


async def test_die_ventil_schwellen_kommen_aus_der_antwort(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Die Oberflaeche beschriftet „>= 90 % offen" nicht selbst.

    Alle vier Schwellen stehen in der Antwort und stammen aus
    ``config.py``. Eine getippte Schwelle ist nach dem ersten
    Nachjustieren genau dort falsch, wo sie erklaeren soll.
    """
    await _login(http_client, users["admin"], users["password"])
    body = (await http_client.get("/api/v1/analyse/ventile")).json()
    settings = get_settings()

    assert body["limit_pct"] == settings.ventil_limit_pct
    assert body["zu_pct"] == settings.ventil_zu_pct
    assert body["schwelle_anteil_pct"] == settings.ventil_anteil_pct
    assert float(body["zu_warm_delta_k"]) == float(settings.zu_warm_delta_k)


async def test_die_ursachen_stehen_vollstaendig_in_der_antwort(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Vier Ursachen fuer „zu warm ohne Heizen" — und keine Auswahl.

    Welche es ist, sieht man am Haus. Die Antwort nennt deshalb alle vier
    und ueberlaesst der Oberflaeche keine Reihenfolge nach
    Wahrscheinlichkeit.
    """
    await _login(http_client, users["admin"], users["password"])
    body = (await http_client.get("/api/v1/analyse/ventile")).json()

    assert body["zu_warm_ursachen"] == [
        "Sonne",
        "Nachbarwärme",
        "Steigleitung",
        "Ventil schließt nicht",
    ]


async def test_die_listen_halten_ihre_schwelle_ein(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Keine Zeile unter der Schwelle, und „nie am Limit" ist nicht „verfehlt".

    Die zweite Haelfte ist der Punkt: ``soll_erreicht`` darf in der Liste
    ``null`` sein (war nie am Limit) — ein ``false`` waere ein Befund,
    den es nicht gibt.
    """
    await _login(http_client, users["admin"], users["password"])
    body = (await http_client.get("/api/v1/analyse/ventile")).json()
    schwelle = body["schwelle_anteil_pct"]

    for zeile in body["am_limit"]:
        assert zeile["anteil_limit_pct"] >= schwelle
        assert zeile["soll_erreicht"] in (True, False, None)
    for zeile in body["zu_warm"]:
        assert zeile["anteil_zu_warm_pct"] >= schwelle
        assert zeile["zimmer"], "jede Zeile nennt ihr Zimmer"
        assert zeile["zone"], "und ihre Zone — zwei Heizkoerper je Zone sind moeglich"


# ---------------------------------------------------------------------------
# Unterreiter „Auffaelligkeiten" und Tipps-Kachel (Spezifikation C und D)
# ---------------------------------------------------------------------------


async def test_die_tipps_kachel_ist_admin_only(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Ein Tipp ist ein Vorschlag, eine Einstellung des Hauses zu aendern.

    Das ist eine Entscheidung des Betreibers; ein Mitarbeiter, der sie auf
    dem Dashboard liest, liest einen Auftrag, den er nicht geben kann. Die
    **Liste** im Reiter Analyse sieht er weiterhin — der Test oben
    beweist das.
    """
    await _login(http_client, users["mitarbeiter"], users["password"])
    assert (await http_client.get("/api/v1/analyse/tipps")).status_code == 403

    await _login(http_client, users["admin"], users["password"])
    resp = await http_client.get("/api/v1/analyse/tipps")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["hoechstzahl"] >= 1
    assert body["min_tage_folge"] >= 1
    assert len(body["tipps"]) <= body["hoechstzahl"]


async def test_die_schranke_steht_in_der_antwort(
    http_client: httpx.AsyncClient, users: dict[str, str], stand: None
) -> None:
    """Die Oberflaeche tippt „fuenf Zimmer" nicht in ihren Text.

    Die Schwellen sind pro Haus verstellbar; eine Zahl im Text waere eine
    zweite Wahrheit und beim ersten Nachjustieren falsch (Paragraph 5.77,
    dieselbe Entscheidung wie bei den Ventil-Schwellen).
    """
    await _login(http_client, users["admin"], users["password"])
    body = (await http_client.get("/api/v1/analyse/auffaelligkeiten")).json()["stand"]

    assert body["fenster_tage"] >= 1
    assert body["min_zimmer"] >= 1
    assert Decimal(str(body["min_anteil_pct"])) > 0
    assert body["von"] < body["bis"]
    assert isinstance(body["weggeklickt_gesamt"], int)
    # Der Zeitpunkt des Standes, den die Oberflaeche als „Stand: 14:30"
    # zeigt. Ohne ihn waere die Antwort eine Zahlenreihe, der niemand
    # ansehen kann, ob sie von heute ist.
    assert body["berechnet_am"]


async def test_ohne_schnappschuss_wird_gerechnet(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Kein Stand heisst ``stand: null`` — und **nicht** eine leere Liste.

    Diese Probe ist der Beleg dafuer, dass der Endpunkt den Schnappschuss
    liest und nicht selbst rechnet: ohne die ``stand``-Fixture gibt es
    keinen, und eine Antwort mit Zahlen waere hier der Befund, dass die
    19 Sekunden noch im Abruf stecken.

    Eine leere Liste hiesse „nichts gefunden", und das ist das Gegenteil
    von „noch nicht gerechnet" (Paragraph 5.79).
    """
    await _login(http_client, users["admin"], users["password"])
    resp = await http_client.get("/api/v1/analyse/auffaelligkeiten")

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"stand": None}

    # Dieselbe Aussage fuer die Tipps-Kachel: keine Tipps, aber mit Grund.
    tipps = (await http_client.get("/api/v1/analyse/tipps")).json()
    assert tipps["tipps"] == []
    assert tipps["berechnet_am"] is None


async def test_jede_zeile_traegt_regel_fall_und_zahlen(
    http_client: httpx.AsyncClient, users: dict[str, str], stand: None
) -> None:
    """Was die Oberflaeche zum Wegklicken braucht, steht in jeder Zeile.

    Ohne ``regel`` **und** ``schluessel`` koennte sie nur die ganze Regel
    wegklicken — „Etage 2 dreht hoch" weggeklickt heisst aber nicht, dass
    „Etage 3 dreht hoch" weg ist.
    """
    await _login(http_client, users["admin"], users["password"])
    body = (await http_client.get("/api/v1/analyse/auffaelligkeiten")).json()["stand"]

    for zeile in body["auffaelligkeiten"]:
        assert zeile["regel"]
        for posten in zeile["posten"]:
            assert posten["text"]
            assert posten["room_id"] is None or isinstance(posten["room_id"], int)
        assert zeile["schluessel"].startswith(zeile["regel"])
        assert 1 <= zeile["nummer"] <= 20
        assert zeile["titel"] and zeile["befund"]
        assert zeile["vorschlag"]["text"]
        assert zeile["kategorie"] in ("komfort", "sparen", "technik")
        assert zeile["umfang"] in ("gruppe", "zimmer", "geraet", "haus")
        assert isinstance(zeile["betroffene"], list)
        for eintrag in zeile["betroffene"]:
            assert eintrag["text"]
            assert eintrag["room_id"] is None or isinstance(eintrag["room_id"], int)
        assert zeile["vorschlag"]["ziel_art"] in (
            None,
            "zimmer",
            "geraet",
            "geraete",
            "raumtypen",
            "zeiten",
            "temperaturen",
        )
        assert isinstance(zeile["zahlen"], dict)
        assert isinstance(zeile["tipp_faehig"], bool)


async def test_die_marke_geht_als_zeichenkette_hinaus() -> None:
    """``ziel_art`` steht als „zimmer" in der Antwort, nicht als „ZielArt.ZIMMER".

    Die Zusicherung ist kleiner, als sie aussieht, und genau deshalb hier:
    ``ZielArt`` ist eine ``StrEnum`` und kaeme heute auch ohne
    ``.value`` richtig heraus. Wer das Feld spaeter auf eine gewoehnliche
    ``Enum`` umstellt, bekommt ``"ZielArt.ZIMMER"`` in der Antwort — und
    in der Oberflaeche einen Knopf ohne Ziel, weil die Zuordnung die Marke
    nicht kennt. Die Zeile oben prueft nur, was gerade vorkommt; diese
    prueft den Fall, den es noch nicht gibt.

    ``async`` ohne ein einziges ``await``: diese Datei setzt
    ``pytest.mark.asyncio`` fuer das ganze Modul, und eine gewoehnliche
    Funktion wuerde dieselbe Marke mitbekommen und eine Warnung
    ausloesen.
    """
    gelesen = _vorschlag_read(Vorschlag(text="x", ziel_art=ZielArt.ZIMMER, ziel_id=4))

    assert gelesen.model_dump(mode="json")["ziel_art"] == "zimmer"
    assert gelesen.model_dump(mode="json")["ziel_id"] == 4
    ohne = _vorschlag_read(Vorschlag(text="x"))
    assert ohne.model_dump(mode="json")["ziel_art"] is None


async def test_wartende_regeln_haben_einen_namen(
    http_client: httpx.AsyncClient, users: dict[str, str], stand: None
) -> None:
    """„Sammelt Daten" nennt die Regel — sonst sieht sie aus wie fehlend.

    Ob jemand wartet, haengt am Datenbestand des Laeufers; geprueft ist,
    dass eine wartende Zeile vollstaendig ist (Paragraph 5.79).
    """
    await _login(http_client, users["admin"], users["password"])
    body = (await http_client.get("/api/v1/analyse/auffaelligkeiten")).json()["stand"]

    for wartend in body["wartend"]:
        assert wartend["titel"]
        if wartend["grund"] is None:
            assert wartend["nummer"] in (6, 20), "ohne Grund warten nur die Wetter-Regeln"
            assert wartend["tage_vorhanden"] < wartend["tage_noetig"]
        else:
            # S1 vom 10.12.2026: Regel 7 schweigt mit Grund. Die Zahlen
            # stehen dann auf 0 — sie beschreiben Wettertage, und darauf
            # wartet sie nicht. Geprueft ist, dass der Satz da ist: eine
            # Zeile ohne Grund und ohne Tage waere die leere Aussage
            # „urteilt nicht, warum sagt niemand" (Paragraph 5.79).
            assert wartend["nummer"] == 7
            assert "urteilt wieder ab" in wartend["grund"]


async def test_wegklicken_und_zurueckholen_laufen_durch(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Hin und zurueck, und der Rueckweg zweimal.

    Der zweite Rueckweg ist der Punkt: **kein 404**, wenn es kein
    Wegklicken gab — das Ziel ist erreicht, der Fall ist sichtbar
    (``analyse.zurueckholen_api``).
    """
    await _login(http_client, users["admin"], users["password"])
    fall = {
        "regel": "tags_hoch",
        "schluessel": "tags_hoch:api-test",
        "zimmer": 3,
        "anteil_pct": 40,
    }

    assert (
        await http_client.post("/api/v1/analyse/auffaelligkeiten/wegklicken", json=fall)
    ).status_code == 204
    assert (
        await http_client.post("/api/v1/analyse/auffaelligkeiten/zurueckholen", json=fall)
    ).status_code == 204
    assert (
        await http_client.post("/api/v1/analyse/auffaelligkeiten/zurueckholen", json=fall)
    ).status_code == 204


async def test_ein_mitarbeiter_darf_wegklicken(
    http_client: httpx.AsyncClient, users: dict[str, str]
) -> None:
    """Wer das Haus betreut, darf eine Zeile als gesehen markieren.

    Die **Einstellung** aendert das nicht — der Vorschlag bleibt ein
    Vorschlag, und die Kachel aendert ohnehin nichts (Spezifikation D).
    """
    await _login(http_client, users["mitarbeiter"], users["password"])
    fall = {
        "regel": "frei_ventil_offen",
        "schluessel": "frei_ventil_offen:api-test",
        "zimmer": 1,
        "anteil_pct": None,
    }
    assert (
        await http_client.post("/api/v1/analyse/auffaelligkeiten/wegklicken", json=fall)
    ).status_code == 204
    assert (
        await http_client.post("/api/v1/analyse/auffaelligkeiten/zurueckholen", json=fall)
    ).status_code == 204


async def test_wegklicken_ohne_anmeldung_wird_abgewiesen(http_client: httpx.AsyncClient) -> None:
    http_client.cookies.clear()
    for pfad in ("wegklicken", "zurueckholen"):
        resp = await http_client.post(
            f"/api/v1/analyse/auffaelligkeiten/{pfad}",
            json={"regel": "tags_hoch", "schluessel": "tags_hoch:x", "zimmer": 1},
        )
        assert resp.status_code == 401


@pytest.mark.parametrize(
    "fall",
    [
        {"regel": "tags_hoch", "schluessel": "tags_hoch:x", "zimmer": -1},
        {"regel": "tags_hoch", "schluessel": "x" * 161, "zimmer": 1},
        {"regel": "r" * 51, "schluessel": "x", "zimmer": 1},
        {"regel": "tags_hoch", "schluessel": "tags_hoch:x", "zimmer": 1, "anteil_pct": 101},
    ],
)
async def test_ein_unmoeglicher_zahlenstand_wird_abgewiesen(
    http_client: httpx.AsyncClient, users: dict[str, str], fall: dict[str, object]
) -> None:
    """Die Laengen sind die der Spalten, die Grenzen die der Prozentskala.

    Ein zu langer Schluessel waere sonst ein 500 aus der Datenbank
    (``String(160)``) — und ein Anteil von 101 Prozent eine Zahl, an der
    das Wiederkommen gemessen wird (Paragraph 5.49).
    """
    await _login(http_client, users["admin"], users["password"])
    resp = await http_client.post("/api/v1/analyse/auffaelligkeiten/wegklicken", json=fall)
    assert resp.status_code == 422, resp.text
