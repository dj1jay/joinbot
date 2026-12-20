#!/usr/bin/env python3
"""Tests für joinbot: python3 -m unittest test_joinbot -v"""
import configparser
import json
import os
import tempfile
import unittest

import joinbot as jb

ADMIN = -100999
FUNKNETZ = -100111
SVXCUBE = -100333


class FakeApi:
    def __init__(self):
        self.calls = []
        self.fail = {}          # method -> TelegramError
        self.blocked = set()    # chat_ids, die nicht angeschrieben werden können

    def call(self, method, **params):
        params.pop("_timeout", None)
        params = {k: v for k, v in params.items() if v is not None}
        self.calls.append((method, params))
        if method in self.fail:
            raise self.fail[method]
        if method == "sendMessage":
            if params["chat_id"] in self.blocked:
                raise jb.TelegramError(403, "Forbidden: bot can't initiate conversation")
            return {"message_id": len(self.calls), "chat": {"id": params["chat_id"]}}
        return True

    def sent(self, chat_id):
        return [p for m, p in self.calls if m == "sendMessage" and p["chat_id"] == chat_id]

    def cards(self, chat_id=ADMIN):
        """Karten mit Angaben, ohne die Hinweise 'Antworten stehen aus'."""
        return [p for p in self.sent(chat_id) if p["text"].startswith("🆕")]

    def notices(self, chat_id=ADMIN):
        return [p for p in self.sent(chat_id) if p["text"].startswith("⏳")]

    def methods(self):
        return [m for m, _ in self.calls]


def make_bot(tmp, radioid=None, **overrides):
    own = os.path.join(tmp, "own.txt")
    bnetza = os.path.join(tmp, "bnetza.txt")
    with open(own, "w") as fh:
        fh.write("dl1abc\nDJ1JAY Jens\n")
    with open(bnetza, "w") as fh:
        fh.write("DL1ABC, A, Max Mustermann; Hauptstr. 1, 99084 Erfurt\n"
                 "DJ1JAY, A, Jens Beispiel; 98527 Suhl\n")
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read_dict(jb.DEFAULTS)
    cfg.read_dict({
        "telegram": {"admin_chat": str(ADMIN), "state_file": os.path.join(tmp, "state.json")},
        "check": {"list": own, "bnetza": bnetza, "cache_dir": ""},
        "group:funknetz": {"chat": "@fm_fune_dl", "name": "FM-Funknetz"},
        "group:svxcube": {"chat": "@svxcube", "name": "SvxCube"},
    })
    for key, val in overrides.items():
        section, option = key.split("__")
        cfg.set(section, option, val)

    def fetch(url):
        call = url.rsplit("=", 1)[1]
        if radioid is None:
            raise OSError("offline")
        return json.dumps({"results": radioid.get(call, [])})

    api = FakeApi()
    bot = jb.build(cfg, api, fetch=fetch)
    bot.clock = 1_700_000_000.0
    bot.now = lambda: bot.clock
    return bot, api


def join(bot, user_id=42, chat_id=FUNKNETZ, username="fm_fune_dl", first="Max", tg_user="maxfunk"):
    sender = {"id": user_id, "first_name": first}
    if tg_user:
        sender["username"] = tg_user
    bot.handle_update({"chat_join_request": {
        "chat": {"id": chat_id, "username": username, "type": "supergroup"},
        "from": sender,
        "user_chat_id": user_id, "bio": "73!"}})


def say(bot, text, user_id=42, tg_user="maxfunk"):
    sender = {"id": user_id}
    if tg_user:
        sender["username"] = tg_user
    bot.handle_update({"message": {"chat": {"id": user_id, "type": "private"},
                                   "from": sender, "text": text}})


def answer_all(bot, user_id=42, call="DL1ABC"):
    for text in ("Max", call, "Erfurt", "Bin seit 2010 QRV und nutze SvxLink."):
        say(bot, text, user_id)


def click(bot, data, chat_id=ADMIN, admin="dj1jay"):
    bot.handle_update({"callback_query": {
        "id": "cb1", "data": data, "from": {"id": 7, "username": admin},
        "message": {"chat": {"id": chat_id}, "message_id": 1}}})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)


class FlowTest(Base):
    def test_full_flow_approve(self):
        bot, api = make_bot(self.tmp.name, radioid={"DL1ABC": [
            {"callsign": "DL1ABC", "fname": "Max", "surname": "M", "city": "Erfurt",
             "country": "Germany", "id": 2621234}]})
        join(bot)
        self.assertIn("1/4", api.sent(42)[0]["text"])
        self.assertIn("FM-Funknetz", api.sent(42)[0]["text"])
        answer_all(bot)

        card = api.cards()[0]
        for part in ("Max", "DL1ABC", "Erfurt", "SvxLink", "73!", "Eigene Liste",
                     "Max Mustermann", "ID 2621234"):
            self.assertIn(part, card["text"])
        self.assertEqual(card["text"].count("✅"), 3)
        self.assertEqual(len(card["reply_markup"]["inline_keyboard"][0]), 2)
        self.assertNotIn("approveChatJoinRequest", api.methods())

        click(bot, f"ok:42:{FUNKNETZ}")
        self.assertIn(("approveChatJoinRequest", {"chat_id": FUNKNETZ, "user_id": 42}), api.calls)
        edit = [p for m, p in api.calls if m == "editMessageText"][-1]
        self.assertIn("Freigeschaltet", edit["text"])
        self.assertIn("@dj1jay", edit["text"])
        self.assertNotIn("reply_markup", edit)
        self.assertIn("freigeschaltet", api.sent(42)[-1]["text"])
        self.assertEqual(bot.store.apps, {})
        self.assertEqual(bot.store.history[str(FUNKNETZ)][0]["decision"], "approved")

    def test_decline(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        answer_all(bot)
        click(bot, f"no:42:{FUNKNETZ}")
        self.assertIn(("declineChatJoinRequest", {"chat_id": FUNKNETZ, "user_id": 42}), api.calls)
        self.assertIn("nicht angenommen", api.sent(42)[-1]["text"])

    def test_checks_missing_and_unavailable(self):
        bot, api = make_bot(self.tmp.name)          # RadioID offline
        join(bot)
        answer_all(bot, call="dl9zzz/p")
        text = api.cards()[0]["text"]
        self.assertIn("DL9ZZZ", text)
        self.assertEqual(text.count("❌"), 2)        # eigene Liste, BNetzA
        self.assertIn("❔ <b>RadioID:</b> nicht erreichbar", text)

    def test_foreign_call_skips_bnetza(self):
        bot, api = make_bot(self.tmp.name, radioid={})
        join(bot)
        answer_all(bot, call="OE1ABC")
        self.assertIn("kein deutsches Rufzeichen", api.cards()[0]["text"])

    def test_invalid_call_is_asked_again(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        say(bot, "Max")
        say(bot, "hab ich vergessen")
        self.assertIn("nicht nach einem Rufzeichen", api.sent(42)[-1]["text"])
        self.assertIn("2/4", api.sent(42)[-1]["text"])
        say(bot, "kein")
        self.assertIn("3/4", api.sent(42)[-1]["text"])
        say(bot, "Erfurt")
        say(bot, "kurz")
        self.assertIn("4/4", api.sent(42)[-1]["text"])
        say(bot, "Ich höre bisher nur mit und lerne für die Prüfung.")
        self.assertIn("Kein Rufzeichen angegeben", api.cards()[0]["text"])

    def test_no_call_can_be_forbidden(self):
        bot, api = make_bot(self.tmp.name, dialog__allow_no_call="no")
        join(bot)
        say(bot, "Max")
        say(bot, "kein")
        self.assertIn("brauchst du ein Rufzeichen", api.sent(42)[-1]["text"])

    def test_groups_are_independent(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        answer_all(bot)
        click(bot, f"ok:42:{FUNKNETZ}")
        api.calls.clear()
        join(bot, chat_id=SVXCUBE, username="svxcube")
        self.assertIn("SvxCube", api.sent(42)[0]["text"])       # wird neu befragt
        self.assertNotIn("approveChatJoinRequest", api.methods())
        answer_all(bot)
        self.assertIn("Beitrittsanfrage SvxCube", api.cards()[0]["text"])
        self.assertIn("reply_markup", api.cards()[0])

    def test_second_request_waits_for_first_dialog(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        join(bot, chat_id=SVXCUBE, username="svxcube")
        self.assertIn("geht es damit weiter", api.sent(42)[-1]["text"])
        answer_all(bot)
        self.assertIn("SvxCube", api.sent(42)[-1]["text"])
        self.assertIn("1/4", api.sent(42)[-1]["text"])
        answer_all(bot)
        self.assertEqual(len(api.cards()), 2)

    def test_unknown_group_ignored(self):
        bot, api = make_bot(self.tmp.name)
        join(bot, chat_id=-100555, username="fremd")
        self.assertEqual(api.calls, [])

    def test_button_only_works_in_admin_chat(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        answer_all(bot)
        click(bot, f"ok:42:{FUNKNETZ}", chat_id=-100123)
        self.assertNotIn("approveChatJoinRequest", api.methods())
        self.assertEqual(len(bot.store.apps), 1)

    def test_button_before_answers_does_nothing(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        click(bot, f"ok:42:{FUNKNETZ}")
        self.assertNotIn("approveChatJoinRequest", api.methods())

    def test_telegram_error_keeps_request_open(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        answer_all(bot)
        api.fail["approveChatJoinRequest"] = jb.TelegramError(400, "Bad Request: not enough rights")
        click(bot, f"ok:42:{FUNKNETZ}")
        self.assertEqual(len(bot.store.apps), 1)
        answer = [p for m, p in api.calls if m == "answerCallbackQuery"][-1]
        self.assertIn("not enough rights", answer["text"])

    def test_withdrawn_request_is_closed(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        answer_all(bot)
        api.fail["approveChatJoinRequest"] = jb.TelegramError(400, "Bad Request: HIDE_REQUESTER_MISSING")
        click(bot, f"ok:42:{FUNKNETZ}")
        self.assertEqual(bot.store.apps, {})
        self.assertIn("existiert nicht mehr", [p for m, p in api.calls if m == "editMessageText"][-1]["text"])

    def test_user_cannot_be_messaged(self):
        bot, api = make_bot(self.tmp.name)
        api.blocked.add(42)
        join(bot)
        self.assertIn("nicht angeschrieben", api.cards()[0]["text"])
        self.assertIn("reply_markup", api.cards()[0])

    def test_cancel_keeps_request_and_can_restart(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        say(bot, "Max")
        say(bot, "/abbrechen")
        self.assertNotIn("declineChatJoinRequest", api.methods())
        self.assertIn("/start", api.sent(42)[-1]["text"])
        say(bot, "hallo?")
        self.assertIn("ruht", api.sent(42)[-1]["text"])
        say(bot, "/start")
        self.assertIn("1/4", api.sent(42)[-1]["text"])
        answer_all(bot)
        click(bot, f"ok:42:{FUNKNETZ}")
        self.assertIn("approveChatJoinRequest", api.methods())

    def test_cancel_with_two_groups_restarts_both(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        join(bot, chat_id=SVXCUBE, username="svxcube")
        say(bot, "/abbrechen")
        say(bot, "/start")
        answer_all(bot)
        answer_all(bot)
        self.assertEqual(len(api.cards()), 2)

    def test_new_request_after_cancel_starts_fresh(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        say(bot, "/abbrechen")
        join(bot)
        self.assertIn("1/4", api.sent(42)[-1]["text"])
        self.assertEqual(len(bot.store.apps), 1)

    def test_timeout_pauses_instead_of_declining(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        bot.clock += 23 * 3600
        bot.tick()
        self.assertEqual(bot.store.apps[f"42:{FUNKNETZ}"]["state"], "asking")
        bot.clock += 2 * 3600
        bot.tick()
        self.assertNotIn("declineChatJoinRequest", api.methods())
        self.assertEqual(bot.store.apps[f"42:{FUNKNETZ}"]["state"], "paused")
        say(bot, "/start")
        bot.tick()                                   # die Frist beginnt neu
        self.assertEqual(bot.store.apps[f"42:{FUNKNETZ}"]["state"], "asking")

    def test_admins_see_request_before_answers(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        note = api.notices()[0]
        self.assertIn("FM-Funknetz", note["text"])
        self.assertIn("stehen noch aus", note["text"])
        self.assertNotIn("reply_markup", note)
        click(bot, f"ok:42:{FUNKNETZ}")              # solange gefragt wird, kein Knopf
        self.assertNotIn("approveChatJoinRequest", api.methods())
        answer_all(bot)
        self.assertIn("deleteMessage", api.methods())  # Hinweis weicht der Karte
        self.assertEqual(len(api.cards()), 1)

    def test_admins_can_decide_after_timeout(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        bot.clock += 25 * 3600
        bot.tick()
        edit = [p for m, p in api.calls if m == "editMessageText"][-1]
        self.assertIn("seit 24 Stunden nicht beantwortet", edit["text"])
        self.assertEqual(len(edit["reply_markup"]["inline_keyboard"][0]), 2)
        click(bot, f"no:42:{FUNKNETZ}")
        self.assertIn("declineChatJoinRequest", api.methods())
        self.assertEqual(bot.store.apps, {})
        self.assertIn("Abgelehnt", [p for m, p in api.calls if m == "editMessageText"][-1]["text"])

    def test_admins_can_decide_after_cancel(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        say(bot, "/abbrechen")
        edit = [p for m, p in api.calls if m == "editMessageText"][-1]
        self.assertIn("abgebrochen", edit["text"])
        click(bot, f"ok:42:{FUNKNETZ}")
        self.assertIn("approveChatJoinRequest", api.methods())

    def test_missing_username_is_sent_back(self):
        bot, api = make_bot(self.tmp.name)
        join(bot, tg_user="")
        self.assertIn("Benutzernamen", api.sent(42)[0]["text"])
        self.assertNotIn("1/4", api.sent(42)[0]["text"])
        self.assertNotIn("declineChatJoinRequest", api.methods())
        note = api.notices()[0]
        self.assertIn("Kein @Benutzername", note["text"])
        self.assertIn("reply_markup", note)
        say(bot, "/start", tg_user="")               # immer noch keiner
        self.assertIn("noch keinen", api.sent(42)[-1]["text"])
        say(bot, "/start", tg_user="neuername")
        self.assertIn("1/4", api.sent(42)[-1]["text"])
        answer_all(bot)
        self.assertIn("@neuername", api.cards()[0]["text"])

    def test_missing_username_can_be_allowed(self):
        bot, api = make_bot(self.tmp.name, dialog__require_username="no")
        join(bot, tg_user="")
        self.assertIn("1/4", api.sent(42)[0]["text"])

    def test_admin_can_decline_missing_username(self):
        bot, api = make_bot(self.tmp.name)
        join(bot, tg_user="")
        click(bot, f"no:42:{FUNKNETZ}")
        self.assertIn("declineChatJoinRequest", api.methods())

    def test_review_does_not_time_out(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        answer_all(bot)
        bot.clock += 100 * 3600
        bot.tick()
        self.assertEqual(len(bot.store.apps), 1)

    def test_duplicate_call_and_earlier_decline_are_flagged(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        answer_all(bot)
        click(bot, f"ok:42:{FUNKNETZ}")
        join(bot, user_id=43)
        answer_all(bot, user_id=43)
        self.assertIn("anderen Telegram-Konto verwendet (ID 42)", api.cards()[-1]["text"])
        click(bot, f"no:43:{FUNKNETZ}")
        join(bot, user_id=43)
        answer_all(bot, user_id=43)
        self.assertIn("schon einmal abgelehnt", api.cards()[-1]["text"])

    def test_auto_approve_only_from_own_list(self):
        bot, api = make_bot(self.tmp.name)
        bot.groups[0].auto_approve = True
        join(bot)
        answer_all(bot)
        self.assertIn("approveChatJoinRequest", api.methods())
        self.assertNotIn("reply_markup", api.cards()[0])
        api.calls.clear()
        join(bot, user_id=50)
        answer_all(bot, user_id=50, call="DL9ZZZ")          # nicht in der eigenen Liste
        self.assertNotIn("approveChatJoinRequest", api.methods())
        self.assertIn("reply_markup", api.cards()[0])

    def test_manual_decision_in_telegram_closes_request(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        answer_all(bot)
        bot.handle_update({"chat_member": {
            "chat": {"id": FUNKNETZ}, "from": {"id": 7, "username": "dj1jay"},
            "new_chat_member": {"user": {"id": 42}, "status": "member"}}})
        self.assertEqual(bot.store.apps, {})
        self.assertNotIn("approveChatJoinRequest", api.methods())

    def test_state_survives_restart(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        say(bot, "Max")
        bot2, api2 = make_bot(self.tmp.name)
        say(bot2, "DL1ABC")
        self.assertIn("3/4", api2.sent(42)[-1]["text"])

    def test_html_is_escaped(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        for text in ("<b>Max</b>", "DL1ABC", "A&B", "Ich bin <i>neu</i> hier."):
            say(bot, text)
        text = api.cards()[0]["text"]
        self.assertIn("&lt;b&gt;Max&lt;/b&gt;", text)
        self.assertIn("A&amp;B", text)

    def test_admin_commands(self):
        bot, api = make_bot(self.tmp.name)
        join(bot)
        answer_all(bot)
        for cmd in ("/id", "/offen", "/status"):
            bot.handle_update({"message": {"chat": {"id": ADMIN, "type": "supergroup"},
                                           "from": {"id": 7}, "text": cmd}})
        texts = [p["text"] for p in api.sent(ADMIN)[2:]]
        self.assertIn(str(ADMIN), texts[0])
        self.assertIn("DL1ABC", texts[1])
        self.assertIn("BNetzA: 2 Rufzeichen", texts[2])
        api.calls.clear()
        bot.handle_update({"message": {"chat": {"id": -100123, "type": "supergroup"},
                                       "from": {"id": 7}, "text": "/offen"}})
        self.assertEqual(api.calls, [])


class ListTest(Base):
    def test_parse(self):
        calls = jb.CallList.parse("DL1ABC, A, Max; Weg 1a, 99084 Erfurt\n9a1aa\nHB9XYZ;x\nB4 12345")
        self.assertEqual(set(calls), {"DL1ABC", "9A1AA", "HB9XYZ"})

    def test_find_call(self):
        self.assertEqual(jb.find_call("dj1jay-p50"), "DJ1JAY")
        self.assertEqual(jb.find_call("mein call ist DN9ABC/p"), "DN9ABC")
        self.assertEqual(jb.find_call("keine ahnung"), "")

    def test_url_list_falls_back_to_cache(self):
        cache = os.path.join(self.tmp.name, "c.txt")
        state = {"ok": True}

        def fetch(url):
            if not state["ok"]:
                raise OSError("down")
            return "DL1ABC\n"

        lst = jb.CallList("X", "https://example.invalid/l.txt", 3600, cache, fetch=fetch)
        lst.update()
        self.assertEqual(lst.lookup("dl1abc"), "DL1ABC")
        state["ok"] = False
        fresh = jb.CallList("X", "https://example.invalid/l.txt", 3600, cache, fetch=fetch)
        fresh.update()
        self.assertTrue(fresh.usable)
        self.assertTrue(fresh.error)

    def test_missing_file_is_reported_once(self):
        lst = jb.CallList("X", os.path.join(self.tmp.name, "fehlt.txt"))
        with self.assertLogs("joinbot", "WARNING") as logs:
            lst.update()
            lst.update()
            lst.update()
        self.assertEqual(len(logs.output), 1)
        self.assertFalse(lst.usable)

    def test_file_reloads_on_change(self):
        path = os.path.join(self.tmp.name, "l.txt")
        with open(path, "w") as fh:
            fh.write("DL1ABC\n")
        lst = jb.CallList("X", path)
        lst.update()
        with open(path, "w") as fh:
            fh.write("DL1ABC\nDL2DEF\n")
        os.utime(path, (1, 1))
        lst.update()
        self.assertIsNotNone(lst.lookup("DL2DEF"))

    def test_missing_admin_chat_leaves_requests_pending(self):
        bot, api = make_bot(self.tmp.name, telegram__admin_chat="")
        join(bot)
        self.assertEqual(api.calls, [])
        bot.handle_update({"message": {"chat": {"id": ADMIN, "type": "supergroup"},
                                       "from": {"id": 7}, "text": "/id"}})
        self.assertIn(str(ADMIN), api.sent(ADMIN)[0]["text"])

    def test_admin_chat_must_be_numeric(self):
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_dict(jb.DEFAULTS)
        cfg.read_dict({"group:x": {"chat": "@x", "admin_chat": "@admins"}})
        with self.assertRaises(ValueError):
            jb.load_groups(cfg)


if __name__ == "__main__":
    unittest.main()
