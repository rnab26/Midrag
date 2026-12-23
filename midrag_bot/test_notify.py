"""Un abonnement push mort ne doit plus rester muet (incident du 22 déc. 2026).

Lancer : python -m unittest midrag_bot/test_notify.py  (depuis la racine)
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import bot  # noqa: E402
import push  # noqa: E402


class NotifySuivi(unittest.TestCase):
    def call(self, status, ok):
        def fake_send(*a, **k):
            push.LAST_STATUS = status
            return ok
        with mock.patch.object(bot, "send_push", side_effect=fake_send), \
             mock.patch.object(bot, "_open_issue_once") as opened, \
             mock.patch.object(bot, "_close_issue") as closed:
            bot.notify("t", "b", tag="x")
        return opened, closed

    def test_abonnement_mort_ouvre_une_issue(self):
        opened, closed = self.call("dead", False)
        opened.assert_called_once()
        self.assertEqual(opened.call_args[0][0], bot.PUSH_ISSUE_TITLE)
        closed.assert_not_called()

    def test_notification_passee_referme(self):
        opened, closed = self.call("ok", True)
        opened.assert_not_called()
        closed.assert_called_once()

    def test_notifications_jamais_activees_rien(self):
        opened, closed = self.call("", False)
        opened.assert_not_called()
        closed.assert_not_called()


if __name__ == "__main__":
    unittest.main()
