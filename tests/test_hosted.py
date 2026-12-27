"""The app on Postgres, as a host runs it: several copies, no files, no clock.

    BOT_PG=postgresql://user@host/empty_database python -m unittest tests.test_hosted

Skipped without BOT_PG. It clears the app's own schema in that database, so never point it at one in use."""
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import engine, kitchen, pg, push, store  # noqa: E402
from tests import test_bots, test_real_app, test_studio  # noqa: E402

FILES = store.reset


def empty(path):
    import psycopg
    with store.LOCK:
        if store._db and store._db.c.c:
            store._db.c.c.close()
        FILES(path)
        kitchen._boards.clear()
        pg._seen.clear()
        with psycopg.connect(store.URL, autocommit=True) as c:
            c.execute(f"drop schema if exists {pg.SPACE} cascade")


def another():
    """What a second copy of the app has: its own connection and its own memory."""
    return pg.DB(store.URL, store.SCHEMA, store.ADDED, store._Tx, threading.RLock())


@unittest.skipUnless(store.URL, "needs BOT_PG")
class Copies(test_bots.Base):
    def test_two_copies_starting_at_once_both_come_up(self):
        empty("")
        got = []
        ts = [threading.Thread(target=lambda: got.append(another())) for _ in range(6)]
        [t.start() for t in ts], [t.join() for t in ts]
        self.assertEqual(len(got), 6)

    def test_a_change_in_one_copy_is_seen_in_the_other(self):
        engine.cannot_come(self.p("ramesh"), self.tomorrow("ramesh")["id"], "fever")
        self.assertTrue(another().one("select * from covers where ws=? and state='calling'", self.ws))

    def test_an_undone_change_leaves_nothing(self):
        with self.assertRaises(ZeroDivisionError):
            with store.db().tx():
                store.db().run("update people set name='X' where id=?", self.p("ramesh")["id"])
                1 / 0
        self.assertEqual(self.p("ramesh")["name"], "Ramesh")

    def test_rows_saved_together_keep_their_text_and_go_when_undone(self):
        odd = "100% sure; it's \\ 'done' ? %s — சரி"
        with store.db().tx():
            for i in range(3):
                store.db().put("notes", id=f"n{i}", ws=self.ws, person="x", text=odd, at=1)
            self.assertEqual(len(store.db().rows("select id from notes where person='x'")), 3)
        self.assertEqual(another().one("select text from notes where id='n2'")["text"], odd)
        with self.assertRaises(ZeroDivisionError):
            with store.db().tx():
                store.db().put("notes", id="n9", ws=self.ws, person="x", text="", at=1)
                1 / 0
        with self.assertRaises(Exception):
            with store.db().tx():
                store.db().put("notes", id="n1", ws=self.ws, person="x", text="", at=1)
        self.assertEqual(len(store.db().rows("select id from notes where person='x'")), 3)

    def test_counters_add_up_across_copies(self):
        ds = [another() for _ in range(4)]

        def add(d):
            for _ in range(10):
                with d.tx():
                    n = (d.one("select n from usage where day='d' and scope='x'") or {"n": 0})["n"]
                    d.run("insert into usage(day,scope,n) values('d','x',?) on conflict(day,scope) do update set n=?", n + 1, n + 1)
        ts = [threading.Thread(target=add, args=(d,)) for d in ds]
        [t.start() for t in ts], [t.join() for t in ts]
        self.assertEqual(store.db().one("select n from usage where day='d' and scope='x'")["n"], 40)

    def test_a_lost_connection_is_opened_again(self):
        store.db().one("select 1 n")
        pid = store.db().one("select pg_backend_pid() n")["n"]
        another().run("select pg_terminate_backend(?)", pid)
        self.assertEqual(self.p("ramesh")["name"], "Ramesh")
        pid = store.db().one("select pg_backend_pid() n")["n"]
        another().run("select pg_terminate_backend(?)", pid)
        time.sleep(0.1)
        with store.db().tx():
            store.db().run("update people set name='R' where id=?", self.p("ramesh")["id"])
        self.assertEqual(self.p("ramesh")["name"], "R")

    def test_the_kitchen_board_is_shared(self):
        p, o = self.p("karthik"), test_bots.IND
        first = kitchen.look(p, o)
        with kitchen.board(self.ws, o) as c:
            c.execute("update menu_stock set physical_count=1 where item_id='PAN'")
        here = dict(kitchen._boards)
        kitchen._boards.clear()  # a copy that has never opened it
        self.assertEqual([x for x in kitchen.look(p, o)["items"] if x["name"] == "Paneer"][0]["left"], 1)
        with kitchen.board(self.ws, o) as c:
            c.execute("update menu_stock set physical_count=7 where item_id='PAN'")
        kitchen._boards.clear()
        kitchen._boards.update(here)  # back in the first copy, which holds an older one
        self.assertEqual([x for x in kitchen.look(p, o)["items"] if x["name"] == "Paneer"][0]["left"], 7)
        self.assertEqual(len(first["items"]), len(kitchen.look(p, o)["items"]))

    def test_a_board_changed_twice_at_once_refuses_the_second(self):
        o = test_bots.IND
        kitchen.look(self.p("karthik"), o)
        with self.assertRaises(engine.Refuse):
            with kitchen.board(self.ws, o) as c:
                c.execute("update menu_stock set physical_count=1 where item_id='PAN'")
                another().run("update boards set v=v+1 where id=?", f"{self.ws}-{o}")

    def test_boards_go_when_the_restaurant_does(self):
        kitchen.look(self.p("karthik"), test_bots.IND)
        kitchen.forget(self.ws)
        self.assertEqual(store.db().rows("select id from boards"), [])

    def test_an_open_screen_moves_the_restaurant_on(self):
        self.gap()
        store.db().run("update calls set at=at-120 where ws=? and state='ringing'", self.ws)
        first = store.db().one("select id from calls where ws=? and state='ringing'", self.ws)["id"]
        self.assertEqual(self.api("karthik", "state").status_code, 200)
        self.assertEqual(store.db().one("select state from calls where id=?", first)["state"], "missed")

    def test_only_one_copy_moves_it_on(self):
        ds, got = [another() for _ in range(5)], []
        for d in ds:
            pg._seen.clear()  # each copy has its own memory of when it last looked
            got.append(pg.due(d, self.ws))
        self.assertEqual(got, [True, False, False, False, False])

    def test_every_copy_signs_notifications_with_the_same_key(self):
        self.assertEqual(push.keys()[1], push.keys()[1])
        self.assertEqual(len(store.db().rows("select * from kept where k='push'")), 1)


def load_tests(loader, tests, pattern):
    """Everything the app promises on files, it promises here too."""
    if not store.URL:
        return tests
    store.reset = empty
    all_ = unittest.TestSuite([loader.loadTestsFromTestCase(Copies)])
    part = [int(x) for x in (os.environ.get("PART") or "0/1").split("/")]

    def flat(s):
        for t in s:
            if isinstance(t, unittest.TestSuite):
                yield from flat(t)
            else:
                yield t
    rest = [t for m in (test_bots, test_real_app, test_studio) for t in flat(loader.loadTestsFromModule(m)) if t.id() != "tests.test_bots.Kitchen.test_boards_go_when_the_restaurant_does"]  # that one looks for files
    all_.addTests(rest[part[0]::part[1]])
    return all_


if __name__ == "__main__":
    unittest.main()
