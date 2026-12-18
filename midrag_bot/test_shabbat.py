"""Tests de shabbat.py et de l'ordre de priorité du bot (aucun réseau).

Lancer : python -m unittest midrag_bot/test_shabbat.py  (depuis la racine)
"""
import os
import sys
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
import shabbat  # noqa: E402

TZ = ZoneInfo("Asia/Jerusalem")
# Horaires réels de Netanya relevés sur Hebcal le 18 déc. 2026.
EVENTS = [
    ("candles", datetime(2026, 12, 18, 16, 18, tzinfo=TZ)),
    ("havdalah", datetime(2026, 12, 19, 17, 19, tzinfo=TZ)),
    ("candles", datetime(2026, 12, 25, 16, 21, tzinfo=TZ)),
    ("havdalah", datetime(2026, 12, 26, 17, 22, tzinfo=TZ)),
]
CFG = shabbat.ShabbatConfig(enabled=True, stop_before_min=150, resume_after_min=120)


def at(day, h, m):
    return datetime(2026, 12, day, h, m, tzinfo=TZ)


class ShabbatWindow(unittest.TestCase):
    def status(self, now, cfg=CFG, events=EVENTS):
        with mock.patch.object(shabbat, "fetch_hebcal_events", return_value=events):
            return shabbat.shabbat_status(cfg, now)[0]

    def test_bornes_2h30_avant_et_2h_apres(self):
        self.assertFalse(self.status(at(18, 13, 47)))   # bougies 16:18 − 2h30 = 13:48
        self.assertTrue(self.status(at(18, 13, 48)))
        self.assertTrue(self.status(at(19, 12, 0)))
        self.assertTrue(self.status(at(19, 19, 18)))    # havdala 17:19 + 2h = 19:19
        self.assertFalse(self.status(at(19, 19, 19)))

    def test_reglage_modifiable(self):
        cfg = shabbat.ShabbatConfig(enabled=True, stop_before_min=60, resume_after_min=30)
        self.assertFalse(self.status(at(18, 15, 0), cfg))
        self.assertTrue(self.status(at(18, 15, 18), cfg))
        self.assertFalse(self.status(at(19, 17, 49), cfg))

    def test_desactive(self):
        self.assertFalse(self.status(at(19, 12, 0), shabbat.ShabbatConfig(enabled=False)))

    def test_fete_collee_a_shabbat_une_seule_periode(self):
        ev = [("candles", at(1, 17, 0)), ("candles", at(2, 18, 0)), ("havdalah", at(3, 18, 30))]
        periods = shabbat.pair_periods(ev, holidays=True)
        self.assertEqual(len(periods), 1)
        self.assertEqual(periods[0].candles, at(1, 17, 0))

    def test_sans_fetes_on_garde_shabbat(self):
        ev = [("candles", at(15, 16, 0)), ("havdalah", at(16, 17, 0)),   # mardi-mercredi : fête
              ("candles", at(18, 16, 18)), ("havdalah", at(19, 17, 19))]  # Shabbat
        periods = shabbat.pair_periods(ev, holidays=False)
        self.assertEqual([p.candles.day for p in periods], [18])

    def test_secours_si_hebcal_injoignable(self):
        with mock.patch.object(shabbat, "fetch_hebcal_events", side_effect=OSError("réseau")):
            periods, source = shabbat.upcoming_periods(CFG, at(18, 12, 0))
        self.assertEqual(source, "calcul local")
        this_week = [p for p in periods if p.candles.day == 18][0]
        self.assertLessEqual(abs((this_week.candles - at(18, 16, 18)).total_seconds()), 180)
        self.assertLessEqual(abs((this_week.havdalah - at(19, 17, 19)).total_seconds()), 180)


class PrioriteDuBot(unittest.TestCase):
    """Shabbat > créneau daté > semaine type."""

    def run_bot(self, now, closed):
        import bot
        cfg = bot.Config(tz=TZ, sector_id=21, token_alert_days=3, planning_alert_days=2, notify_hour=9,
                         windows=[bot.Window("2026-12-17", "00:00", "23:59", "today")],
                         weekly_mode="now", shabbat=CFG)
        calls = []
        fake_now = mock.MagicMock(wraps=datetime)
        fake_now.now.return_value = now
        with mock.patch.dict(os.environ, {"MIDRAG_TOKEN": "x"}), \
             mock.patch.object(bot, "load_config", return_value=cfg), \
             mock.patch.object(bot, "datetime", fake_now), \
             mock.patch.object(bot, "token_expiry", return_value=None), \
             mock.patch.object(bot, "clear_planning_warning"), mock.patch.object(bot, "clear_failure"), \
             mock.patch.object(bot, "shabbat_status", return_value=(closed, "test")), \
             mock.patch.object(bot, "set_slider_status_with_retry",
                               side_effect=lambda t, s, lvl: calls.append(lvl) or {"data": {"currentLevel": lvl}}):
            bot.main()
        return calls

    def test_shabbat_force_pas_dispo(self):
        self.assertEqual(self.run_bot(at(19, 12, 0), closed=True), [0])

    def test_creneau_date_avant_semaine_type(self):
        self.assertEqual(self.run_bot(at(17, 12, 0), closed=False), [2])

    def test_semaine_type_sinon(self):
        self.assertEqual(self.run_bot(at(20, 12, 0), closed=False), [1])


if __name__ == "__main__":
    unittest.main()
