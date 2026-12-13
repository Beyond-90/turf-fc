"""Render every page with Streamlit's AppTest against the throw-away Postgres (real migrations + RPCs). Catches runtime errors."""
import json

import pytest

pytest.importorskip("pgserver")
from streamlit.testing.v1 import AppTest  # noqa: E402

from scripts import devdb  # noqa: E402

SCRIPT = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "scripts" / "dev_preview.py")


@pytest.fixture(scope="module", autouse=True)
def _db():
    devdb.start()
    yield


def run(page="home", **state):
    at = AppTest.from_file(SCRIPT, default_timeout=60)
    at.query_params["p"] = page
    for k, v in state.items():
        at.session_state[k] = v
    return at.run()


@pytest.mark.parametrize("page", ["home", "matches", "sessions", "players", "leaders", "auction", "admin"])
def test_public_pages_render_without_exceptions(page):
    at = run(page)
    assert not at.exception, [e.value for e in at.exception]


def test_home_shows_real_totals_not_fabricated():
    at = run("home")
    html = " ".join(m.value for m in at.markdown)
    assert "Every Game. Every Goal. Every Legacy." in html
    assert ">5<" in html.replace(" ", "")  # five completed [TEST] matches


def test_admin_requires_login_and_public_cannot_write():
    from services import database as db
    at = run("admin")
    assert any("Sign in" in b.label for b in at.button) or at.get("form_submit_button")
    with pytest.raises(db.NotAuthorisedError):
        db.rpc("replace_fixtures", {"p_session": "00000000-0000-4000-8000-000000000001", "p_matches": []})


def test_admin_login_and_pages():
    at = run("admin")
    at.text_input[0].set_value(devdb.DEV_EMAIL)
    at.text_input[1].set_value(devdb.DEV_PASSWORD)
    at.get("form_submit_button")[0].click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Signed in as" in m.value for m in at.markdown)
    # other pages in admin mode (entry editor, squad tools) must also render
    for page, extra in (("matches", {"mc_selected": None}), ("auction", {})):
        at.query_params["p"] = page
        at.run()
        assert not at.exception, (page, [e.value for e in at.exception])


def _login(at):
    at.text_input[0].set_value(devdb.DEV_EMAIL)
    at.text_input[1].set_value(devdb.DEV_PASSWORD)
    at.get("form_submit_button")[0].click()
    return at.run()


def _scheduled_match():
    cur = devdb.start().cursor()
    cur.execute("select m.id, m.home_team_id, m.away_team_id from matches m join sessions s on s.id=m.session_id "
                "where s.name='[TEST] Matchday 0' and m.match_number=6")
    return cur.fetchone()


def _players(team_id):
    cur = devdb.start().cursor()
    cur.execute("select player_id from squads where team_id=%s order by auction_price", (team_id,))
    return [r[0] for r in cur.fetchall()]


def _open_entry(at, mid):
    at.query_params["p"] = "matches"
    at.session_state["mc_selected"] = mid
    return at.run()


def test_entry_validation_blocks_bad_data_then_saves_atomically():
    mid, home, away = _scheduled_match()
    hp = _players(home)
    at = _login(run("admin"))
    at = _open_entry(at, mid)
    assert not at.exception
    k = lambda *p: "me_" + mid + "_" + "_".join(str(x) for x in p)  # noqa: E731
    # goals more than the team score -> blocked, nothing saved
    at.session_state[k("hs")], at.session_state[k("as")] = 1, 0
    at.session_state[k(hp[0], "app")] = True
    at.session_state[k(hp[0], "g")] = 2
    at.run()
    at.button(key=k("save")).click().run()
    assert any("exceed" in e.value for e in at.error), [e.value for e in at.error]
    cur = devdb.start().cursor()
    cur.execute("select status, home_score from matches where id=%s", (mid,))
    assert cur.fetchone() == ("scheduled", None)
    # stats without appearance -> blocked, never auto-fabricated
    at.session_state[k(hp[0], "app")] = False
    at.session_state[k(hp[0], "g")] = 1
    at.run()
    at.button(key=k("save")).click().run()
    assert any("isn't marked as played" in e.value for e in at.error)
    # valid save
    at.session_state[k(hp[0], "app")] = True
    at.session_state[k(hp[0], "g")] = 1
    at.session_state[k(hp[1], "app")] = True
    at.session_state[k(hp[1], "a")] = 1
    at.run()
    at.button(key=k("save")).click().run()
    assert not at.exception and not at.error, [e.value for e in at.error]
    cur.execute("select status, home_score, away_score, version from matches where id=%s", (mid,))
    status, h, a, ver = cur.fetchone()
    assert (status, h, a) == ("full_time", 1, 0)
    cur.execute("select count(*), sum(goals), sum(assists) from player_match_stats where match_id=%s", (mid,))
    assert cur.fetchone() == (2, 1, 1)
    # saving the same state again (edit) does not duplicate stats
    at = _open_entry(at, mid)
    at.button(key=k("save")).click().run()
    cur.execute("select count(*) from player_match_stats where match_id=%s", (mid,))
    assert cur.fetchone()[0] == 2


def test_concurrent_edit_is_detected_not_overwritten():
    mid, home, away = _scheduled_match()
    at = _login(run("admin"))
    at = _open_entry(at, mid)               # admin A loads the editor
    k = lambda *p: "me_" + mid + "_" + "_".join(str(x) for x in p)  # noqa: E731
    # admin B changes the match behind A's back
    devdb.as_admin(devdb.start(), "update matches set home_score = 5, away_score = 5 where id=%s", (mid,), fetch=False)
    at.session_state[k("hs")] = 3
    at.run()
    at.button(key=k("save")).click().run()
    assert any("Conflict" in e.value for e in at.error), [e.value for e in at.error]
    cur = devdb.start().cursor()
    cur.execute("select home_score, away_score from matches where id=%s", (mid,))
    assert cur.fetchone() == (5, 5)         # B's change survived


def test_final_champion_completion_and_read_only():
    import json
    conn = devdb.start()
    cur = conn.cursor()
    cur.execute("select id from sessions where name='[TEST] Matchday 0'")
    sid = cur.fetchone()[0]
    at = _login(run("admin"))
    at.query_params["p"] = "matches"
    at.session_state["mc_session"] = sid
    at.run()
    assert not at.exception
    # league finished -> finalists qualify automatically; admin populates the final
    at.button(key="set_final").click().run()
    assert not at.exception and not at.error
    cur.execute("select t1.team_name, t2.team_name from matches m join teams t1 on t1.id=m.home_team_id join teams t2 on t2.id=m.away_team_id "
                "where m.session_id=%s and m.match_stage='final'", (sid,))
    assert cur.fetchone() == ("Test Alpha", "Test Bravo")          # rank 1 vs rank 2 from the table (7 and 5 pts)
    # the final: 1-1 then penalties 4-3 -> penalty goals are not goals
    cur.execute("select id, version from matches where session_id=%s and match_stage='final'", (sid,))
    fid, ver = cur.fetchone()
    devdb.as_admin(conn, "select save_match_result(%s,%s,'full_time',1,1,4,3,'[]')", (fid, ver))
    at.run()  # same logged-in app instance picks up the DB change
    assert not at.exception
    assert any("Champions" in m.value and "Test Alpha" in m.value for m in at.markdown)
    at.button(key="complete_sess").click().run()
    assert not at.exception and not at.error
    cur.execute("select s.status, t.team_name from sessions s join session_results r on r.session_id=s.id join teams t on t.id=r.champion_team_id where s.id=%s", (sid,))
    assert cur.fetchone() == ("completed", "Test Alpha")
    # completed -> read-only at the database level
    cur.execute("select id, version from matches where session_id=%s and match_number=1", (sid,))
    m1, v1 = cur.fetchone()
    import psycopg2
    with pytest.raises(psycopg2.Error, match="read-only"):
        devdb.as_admin(conn, "select save_match_result(%s,%s,'full_time',9,9,null,null,'[]')", (m1, v1))
    # history pages render with the completed tournament
    for page in ("sessions", "home", "leaders", "players"):
        at = run(page)
        assert not at.exception, (page, [e.value for e in at.exception])
    home = " ".join(m.value for m in at.markdown)
    # tournament total on Home reflects the completed session
    at = run("home")
    assert any("Latest champions" in m.value for m in at.markdown)
    assert any("Test Alpha" in m.value and "1–1 (4–3 pens)" in m.value for m in at.markdown)


def test_admin_can_create_session_and_generate_default_fixtures():
    conn = devdb.start()
    sid = devdb.as_admin(conn, "select create_session_with_teams(%s::jsonb, %s::jsonb)", (
        json.dumps({"name": "[TEST] Fresh", "session_date": "2026-03-01", "start_time": "17:00"}),
        json.dumps([{"team_name": "Team Dimpy"}, {"team_name": "Team Rongeet"}, {"team_name": "Team Soham"}])))[0][0]
    at = _login(run("admin"))
    at.session_state["ad_session"] = sid
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("210 min" in m.value for m in at.markdown)           # default time budget shown: 140+35+30+5
    assert any("Fits the booking" in m.value for m in at.markdown)
    at.button(key=f"gen_{sid}").click().run()
    assert not at.exception and not at.error
    cur = conn.cursor()
    cur.execute("select m.match_number, m.match_stage, h.team_name, a.team_name, to_char(m.scheduled_start at time zone 'Asia/Kolkata','HH24:MI') "
                "from matches m left join teams h on h.id=m.home_team_id left join teams a on a.id=m.away_team_id where m.session_id=%s order by 1", (sid,))
    rows = cur.fetchall()
    assert [(r[2], r[3], r[4]) for r in rows[:6]] == [("Team Dimpy", "Team Rongeet", "17:00"), ("Team Rongeet", "Team Soham", "17:30"),
                                                       ("Team Soham", "Team Dimpy", "18:00"), ("Team Rongeet", "Team Dimpy", "18:30"),
                                                       ("Team Soham", "Team Rongeet", "19:00"), ("Team Dimpy", "Team Soham", "19:30")]
    assert rows[6][1] == "final" and rows[6][4] == "20:00" and rows[6][2] is None


def test_mark_all_played_and_goalkeeper_gets_auto_clean_sheet():
    conn = devdb.start()
    cur = conn.cursor()
    sid = devdb.as_admin(conn, "select create_session_with_teams(%s::jsonb, %s::jsonb)", (
        json.dumps({"name": "[TEST] GK", "session_date": "2026-04-01"}),
        json.dumps([{"team_name": "GK A"}, {"team_name": "GK B"}, {"team_name": "GK C"}])))[0][0]
    cur.execute("select id from teams where session_id=%s order by sort_order", (sid,))
    ta, tb, _tc = [r[0] for r in cur.fetchall()]
    cur.execute("select id from players order by name limit 6")
    pl = [r[0] for r in cur.fetchall()]
    for i, p in enumerate(pl):
        devdb.as_admin(conn, "insert into squads (session_id, team_id, player_id, auction_price) values (%s,%s,%s,0)", (sid, ta if i < 3 else tb, p), fetch=False)
    from datetime import date, time
    from services.fixtures import Timing, fixtures_to_payload, generate_fixtures
    from services.timeutil import combine_ist
    fx = generate_fixtures([str(ta), str(tb), str(_tc)], Timing(start=combine_ist(date(2026, 4, 1), time(17, 0))))
    devdb.as_admin(conn, "select replace_fixtures(%s,%s::jsonb)", (sid, json.dumps(fixtures_to_payload(fx))))
    cur.execute("select id from matches where session_id=%s and match_number=1", (sid,))
    mid = cur.fetchone()[0]
    at = _login(run("admin", mc_session=sid))
    at = _open_entry(at, mid)
    k = lambda *p: "me_" + mid + "_" + "_".join(str(x) for x in p)  # noqa: E731
    at.button(key=k("allplay")).click().run()                      # "All players played"
    assert all(at.session_state[k(p, "app")] for p in pl)
    at.session_state[k("gk", ta)] = pl[0]                          # team A keeper
    at.session_state[k("gk", tb)] = pl[3]                          # team B keeper
    at.session_state[k("hs")], at.session_state[k("as")] = 1, 0
    at.session_state[k(pl[1], "g")] = 1
    at.run()
    at.button(key=k("save")).click().run()
    assert not at.exception and not at.error, [e.value for e in at.error]
    cur.execute("select player_id, is_goalkeeper, clean_sheet from player_match_stats where match_id=%s and is_goalkeeper", (mid,))
    got = {r[0]: r[2] for r in cur.fetchall()}
    assert got == {pl[0]: True, pl[3]: None}   # A conceded 0 -> clean sheet; B conceded 1 -> none
    cur.execute("select count(*) from player_match_stats where match_id=%s", (mid,))
    assert cur.fetchone()[0] == 6
    # two keepers for one team is rejected by the database as well
    cur.execute("select version from matches where id=%s", (mid,))
    v = cur.fetchone()[0]
    import psycopg2
    with pytest.raises(psycopg2.Error, match="one goalkeeper"):
        devdb.as_admin(conn, "select save_match_result(%s,%s,'full_time',1,0,null,null,%s::jsonb)", (mid, v, json.dumps([
            {"player_id": str(pl[0]), "team_id": str(ta), "is_goalkeeper": True}, {"player_id": str(pl[1]), "team_id": str(ta), "is_goalkeeper": True}])))


def test_create_tournament_by_pasting_roster_and_bulk_squad_edit():
    conn = devdb.start()
    cur = conn.cursor()
    roster = "Team 1 - black\nRongeet\nAishik\nAmandeep 5\n\nTeam 2 - red\nDimpy\nDeepak\n\nTeam 3 - blue\nSoham\nsanjiv friend gk\n"
    at = _login(run("admin"))
    at.text_area(key="cs_roster").set_value(roster).run()
    assert not at.exception, [e.value for e in at.exception]
    at.text_input(key="cs_name").set_value("[TEST] Paste").run()
    at.number_input(key="cs_half").set_value(11.0)
    at.number_input(key="cs_ht").set_value(1.5)
    at.number_input(key="cs_gap").set_value(3.0).run()
    assert any("210 min" in m.value for m in at.markdown)           # auto-buffer fills the booking exactly
    at.button(key="cs_go").click().run()
    assert not at.exception and not at.error, [e.value for e in at.error]
    cur.execute("select id, half_duration, halftime_duration, buffer_duration, auction_budget from sessions where name='[TEST] Paste'")
    sid, half, ht, buf, _ = cur.fetchone()
    assert (float(half), float(ht), float(buf)) == (11.0, 1.5, 27.5)
    cur.execute("select t.team_name, p.name, s.auction_price, s.is_captain from squads s join teams t on t.id=s.team_id join players p on p.id=s.player_id "
                "where s.session_id=%s order by 1,2", (sid,))
    got = cur.fetchall()
    assert ("Team Rongeet", "Amandeep", 5, False) in got and ("Team Rongeet", "Rongeet", 0, True) in got
    assert ("Team Soham", "SANJIV GK", 0, False) in got                 # matched the existing registry player, no duplicate
    cur.execute("select count(*) from players where lower(name)='sanjiv friend gk' or lower(name)='sanjiv friend'"); assert cur.fetchone()[0] == 0
    cur.execute("select count(*), count(*) filter (where match_stage='final') from matches where session_id=%s", (sid,)); assert cur.fetchone() == (7, 1)
    # bulk squad edit RPC: swap two players between full-ish teams, atomically
    cur.execute("select s.id, t.id from squads s join teams t on t.id=s.team_id join players p on p.id=s.player_id where s.session_id=%s and p.name in ('AISHIK','DEEPAK') order by p.name", (sid,))
    (a_id, ta), (d_id, td) = cur.fetchall()
    rows = [{"id": str(a_id), "team_id": str(td), "auction_price": 9, "assigned_position": "", "is_captain": False},
            {"id": str(d_id), "team_id": str(ta), "auction_price": 8, "assigned_position": "DEF", "is_captain": False}]
    devdb.as_admin(conn, "select update_squad_rows(%s, %s::jsonb)", (sid, json.dumps(rows)))
    cur.execute("select p.name, t.team_name, s.auction_price from squads s join teams t on t.id=s.team_id join players p on p.id=s.player_id where s.id in (%s,%s) order by 1", (a_id, d_id))
    assert cur.fetchall() == [("AISHIK", "Team Dimpy", 9), ("DEEPAK", "Team Rongeet", 8)]
    # the editor renders for that session
    at.query_params["p"] = "auction"
    at.session_state["au_session"] = sid
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Edit squads" in m.value for m in at.markdown)


def test_squad_goalkeeper_is_prefilled_in_every_match_and_time_picker_is_12h():
    conn = devdb.start()
    cur = conn.cursor()
    sid = devdb.as_admin(conn, "select create_session_with_teams(%s::jsonb, %s::jsonb)", (
        json.dumps({"name": "[TEST] GK default", "session_date": "2026-04-02"}),
        json.dumps([{"team_name": "D A"}, {"team_name": "D B"}, {"team_name": "D C"}])))[0][0]
    cur.execute("select id from teams where session_id=%s order by sort_order", (sid,))
    ta, tb, tc = [r[0] for r in cur.fetchall()]
    cur.execute("select id from players order by name desc limit 4")
    pl = [r[0] for r in cur.fetchall()]
    for i, p in enumerate(pl):
        pos = "GK" if i in (1, 2) else None
        devdb.as_admin(conn, "insert into squads (session_id, team_id, player_id, auction_price, assigned_position) values (%s,%s,%s,0,%s)",
                       (sid, ta if i < 2 else tb, p, pos), fetch=False)
    from datetime import date, time
    from services.fixtures import Timing, fixtures_to_payload, generate_fixtures
    from services.timeutil import combine_ist
    fx = generate_fixtures([str(ta), str(tb), str(tc)], Timing(start=combine_ist(date(2026, 4, 2), time(18, 30))))
    devdb.as_admin(conn, "select replace_fixtures(%s,%s::jsonb)", (sid, json.dumps(fixtures_to_payload(fx))))
    cur.execute("select id from matches where session_id=%s and match_number=1", (sid,))
    mid = cur.fetchone()[0]
    at = _login(run("admin", mc_session=sid))
    at = _open_entry(at, mid)
    k = lambda *p: "me_" + mid + "_" + "_".join(str(x) for x in p)  # noqa: E731
    assert at.session_state[k("gk", ta)] == pl[1] and at.session_state[k("gk", tb)] == pl[2]
    assert at.session_state[k(pl[1], "app")] and not at.session_state[k(pl[0], "app")]
    # 12-hour picker on the create form: 6 / 30 / PM -> 18:30
    at = _login(run("admin"))
    assert [o for o in at.selectbox(key="cs_start_p").options] == ["AM", "PM"]
    at.selectbox(key="cs_start_h").select(6)
    at.selectbox(key="cs_start_m").select(30)
    at.selectbox(key="cs_start_p").select("PM")
    at.run()
    assert not at.exception


def test_admin_can_preapprove_a_permanent_admin_email():
    at = _login(run("admin"))
    inp = [t for t in at.text_input if t.label == "Email address"][0]
    inp.set_value("Friend@Example.test")
    [b for b in at.get("form_submit_button") if "permanent" in str(b.proto.label)][0].click()
    at.run()
    assert not at.exception and not at.error
    cur = devdb.start().cursor()
    cur.execute("select email from admin_allowlist where email='friend@example.test'")
    assert cur.fetchone()


def test_team_passcode_login(monkeypatch):
    from services import database as db
    seen = {}
    monkeypatch.setattr(db, "_secret", lambda n: {"ADMIN_PASSCODE": "12345", "SHARED_ADMIN_EMAIL": "t@x.test", "SHARED_ADMIN_PASSWORD": "pw"}.get(n))
    monkeypatch.setattr(db, "_password_login", lambda a, p, d, c=None: (seen.update(a=a, p=p, d=d), db.st.session_state.__setitem__(db.SESSION_KEY, {"email": d, "access_token": "dev", "refresh_token": "dev", "expires_at": None})))
    monkeypatch.setattr("time.sleep", lambda s: None)
    db._FAILS.clear()
    with pytest.raises(db.DatabaseError, match="Wrong passcode"):
        db.sign_in_shared("a@b.co", "nope")
    with pytest.raises(db.DatabaseError, match="email"):
        db.sign_in_shared("not-an-email", "12345")
    db.sign_in_shared("  Friend@Mail.com ", "12345")
    assert seen == {"a": "t@x.test", "p": "pw", "d": "friend@mail.com"}
    for _ in range(10):
        with pytest.raises(db.DatabaseError):
            db.sign_in_shared("a@b.co", "bad")
    with pytest.raises(db.DatabaseError, match="Too many"):
        db.sign_in_shared("a@b.co", "12345")   # even the right passcode is refused while locked
    db._FAILS.clear()
