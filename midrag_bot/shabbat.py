"""Shabbat et fêtes automatiques : quand faut-il être « pas dispo » ?

Rafi veut arrêter un certain temps avant l'entrée de Shabbat (2h30 par
défaut) et reprendre un certain temps après la sortie (2h par défaut), sans
retoucher le planning chaque vendredi. Les horaires officiels (allumage des
bougies, havdala) viennent de Hebcal (https://www.hebcal.com, API publique,
gratuite, sans clé), pour la ville réglée (Netanya par défaut). Avec les fêtes
activées, les veilles de Yom Tov sont traitées comme Shabbat.

Si Hebcal ne répond pas, un calcul astronomique local (bibliothèque `astral`)
prend le relais pour Shabbat seulement : coucher du soleil − 18 min pour les
bougies, soleil à 8,5° sous l'horizon pour la sortie — les mêmes conventions
que Hebcal (écart constaté : 1 min).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import requests

HEBCAL_URL = "https://www.hebcal.com/hebcal"

# Valeurs par défaut (réglables depuis la page de configuration).
DEFAULT_STOP_BEFORE_MIN = 150   # 2h30 avant l'allumage des bougies
DEFAULT_RESUME_AFTER_MIN = 120  # 2h après la havdala
DEFAULT_GEONAMEID = 294071      # Netanya

# Villes proposées dans la page (identifiants GeoNames vérifiés sur Hebcal),
# avec leurs coordonnées pour le calcul de secours.
CITIES = {
    294071: ("Netanya", 32.33294, 34.85917),
    294946: ("Hadera", 32.44192, 34.90390),
    293397: ("Tel Aviv", 32.08088, 34.78057),
    281184: ("Jerusalem", 31.76904, 35.21633),
    294801: ("Haifa", 32.81303, 34.99928),
}

# Calcul de secours : conventions de Hebcal pour Israël hors Jérusalem/Haïfa.
FALLBACK_CANDLES_BEFORE_SUNSET_MIN = 18
FALLBACK_HAVDALAH_SUN_DEPRESSION = 8.5


@dataclass
class ShabbatConfig:
    enabled: bool = False
    stop_before_min: int = DEFAULT_STOP_BEFORE_MIN
    resume_after_min: int = DEFAULT_RESUME_AFTER_MIN
    holidays: bool = True
    geonameid: int = DEFAULT_GEONAMEID

    @classmethod
    def from_raw(cls, raw: dict | None) -> "ShabbatConfig":
        raw = raw or {}
        return cls(
            enabled=bool(raw.get("enabled", False)),
            stop_before_min=int(raw.get("stop_before_min", DEFAULT_STOP_BEFORE_MIN)),
            resume_after_min=int(raw.get("resume_after_min", DEFAULT_RESUME_AFTER_MIN)),
            holidays=bool(raw.get("holidays", True)),
            geonameid=int(raw.get("geonameid", DEFAULT_GEONAMEID)),
        )


@dataclass
class Period:
    candles: datetime   # allumage des bougies (entrée)
    havdalah: datetime  # sortie

    def closed_window(self, cfg: ShabbatConfig) -> tuple[datetime, datetime]:
        return (
            self.candles - timedelta(minutes=cfg.stop_before_min),
            self.havdalah + timedelta(minutes=cfg.resume_after_min),
        )


def fetch_hebcal_events(cfg: ShabbatConfig, start: date, end: date) -> list[tuple[str, datetime]]:
    """Événements « candles » et « havdalah » entre deux dates, triés."""
    params = {
        "v": "1", "cfg": "json", "c": "on", "M": "on",
        "maj": "on" if cfg.holidays else "off",
        "geonameid": str(cfg.geonameid),
        "start": start.isoformat(), "end": end.isoformat(),
    }
    resp = requests.get(HEBCAL_URL, params=params, timeout=20)
    resp.raise_for_status()
    events = []
    for item in resp.json().get("items", []):
        if item.get("category") in ("candles", "havdalah") and "T" in item.get("date", ""):
            events.append((item["category"], datetime.fromisoformat(item["date"])))
    return sorted(events, key=lambda e: e[1])


def pair_periods(events: list[tuple[str, datetime]], holidays: bool) -> list[Period]:
    """Regroupe bougies → havdala. Plusieurs bougies d'affilée (Shabbat collé à
    une fête) forment une seule période, de la première bougie à la havdala."""
    periods, start = [], None
    for kind, when in events:
        if kind == "candles" and start is None:
            start = when
        elif kind == "havdalah" and start is not None:
            periods.append(Period(start, when))
            start = None
    if not holidays:
        # Sans les fêtes : seules comptent les périodes qui couvrent un samedi.
        periods = [p for p in periods if any(
            (p.candles.date() + timedelta(days=i)).weekday() == 5
            for i in range((p.havdalah.date() - p.candles.date()).days + 1))]
    return periods


def fallback_periods(cfg: ShabbatConfig, around: date, tz: ZoneInfo) -> list[Period]:
    """Shabbat de la semaine précédente, courante et suivante, calculés localement."""
    from astral import Observer
    from astral.sun import SunDirection, sun, time_at_elevation

    _, lat, lon = CITIES.get(cfg.geonameid, CITIES[DEFAULT_GEONAMEID])
    obs = Observer(lat, lon)
    friday = around + timedelta(days=(4 - around.weekday()) % 7) - timedelta(days=7)
    periods = []
    for week in range(3):
        fri = friday + timedelta(days=7 * week)
        sunset = sun(obs, fri, tzinfo=tz)["sunset"]
        candles = sunset - timedelta(minutes=FALLBACK_CANDLES_BEFORE_SUNSET_MIN)
        havdalah = time_at_elevation(obs, -FALLBACK_HAVDALAH_SUN_DEPRESSION,
                                     fri + timedelta(days=1), SunDirection.SETTING, tz)
        periods.append(Period(candles.replace(second=0, microsecond=0),
                              havdalah.replace(second=0, microsecond=0)))
    return periods


def upcoming_periods(cfg: ShabbatConfig, now: datetime) -> tuple[list[Period], str]:
    """Périodes autour de maintenant, et la source utilisée (pour le journal)."""
    start = now.date() - timedelta(days=3)
    end = now.date() + timedelta(days=10)
    try:
        events = fetch_hebcal_events(cfg, start, end)
        periods = pair_periods(events, cfg.holidays)
        if periods:
            return periods, "Hebcal"
    except Exception as exc:  # noqa: BLE001 - réseau, JSON inattendu
        print(f"Hebcal injoignable ({type(exc).__name__}: {exc}) : calcul de secours.")
    return fallback_periods(cfg, now.date(), now.tzinfo), "calcul local"


def shabbat_status(cfg: ShabbatConfig, now: datetime) -> tuple[bool, str]:
    """(True, explication) si on est dans la fenêtre « pas dispo »."""
    if not cfg.enabled:
        return False, ""
    periods, source = upcoming_periods(cfg, now)
    for p in periods:
        closed_from, closed_until = p.closed_window(cfg)
        if closed_from <= now < closed_until:
            return True, (
                f"Shabbat/fête ({source}) : bougies {p.candles:%a %d/%m %H:%M}, sortie "
                f"{p.havdalah:%a %d/%m %H:%M} → pas dispo de {closed_from:%H:%M} "
                f"jusqu'à {closed_until:%a %H:%M}."
            )
    return False, ""
