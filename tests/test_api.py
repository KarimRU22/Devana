from fastapi.testclient import TestClient
from devana.main import app

c = TestClient(app)
SONGS = "Bon Iver - Skinny Love\nMitski - Nobody\nQueen - Kashmir\nAC/DC - Back In Black"


def make(name, room=""):
    r = c.post("/api/readings", data={"name": name, "text": SONGS + f"\n{name} - Theme", "room": room})
    assert r.status_code == 200, r.text
    return r.json()


def test_solo_reading_and_hallucination_guard():
    d = make("Ali")
    assert d["reading"]["headline"]
    assert len(d["reading"]["traits"]) == 5
    # the mock invents one song per scenario: it must be filtered out
    assert all("Invented Song" not in e for s in d["reading"]["scenarios"] for e in s["evidence"])
    assert d["reading"]["grounding"]["dropped"] == 5


def test_too_few_songs():
    assert c.post("/api/readings", data={"name": "x", "text": "one song"}).status_code == 422


def test_sample_and_image():
    assert c.post("/api/readings", data={"name": "s", "sample": "Dad rock"}).json()["source"] == "sample"
    r = c.post("/api/readings", data={"name": "i"}, files={"image": ("a.txt", b"hi", "text/plain")})
    assert r.status_code == 415


def test_room_flow_game_and_validation():
    code = c.post("/api/rooms").json()["code"]
    ids = [make(n, code)["id"] for n in ("A", "B", "C")]
    room = c.get(f"/api/rooms/{code}", params={"me": ids[0]}).json()
    assert len(room["members"]) == 3
    assert not any(m["id"] in ids for m in room["members"])  # private reading ids never leak
    assert [("headline" in m) for m in room["members"]] == [True, False, False]
    from devana.main import pub
    pids = [pub(i) for i in ids]
    sup = c.post(f"/api/rooms/{code}/superlatives").json()
    assert len(sup["awards"]) == 3
    cp = c.get(f"/api/rooms/{code}/compat", params={"a": pids[0], "b": pids[1]}).json()
    assert 0 <= cp["score"] <= 100 and cp["a"] == "A"
    assert c.get(f"/api/rooms/{code}/compat", params={"a": pids[0], "b": pids[0]}).status_code == 422
    game = c.get(f"/api/rooms/{code}/game", params={"me": ids[0]}).json()
    assert len(game["cards"]) == 2 and not any(x["card"] in ids for x in game["cards"])
    assert sorted(p["id"] for p in game["players"]) == sorted(pids[1:])
    # cheat check: card tokens reveal nothing; resolve them the way only the server can
    from devana.main import token
    card_of = {token("card", code, i): i for i in ids}
    cards = [x["card"] for x in game["cards"]]
    right, wrong = cards[0], cards[1]
    res = c.post(f"/api/rooms/{code}/guesses", json={"guesser_id": ids[0], "guesses": {
        right: pub(card_of[right]), wrong: pids[0], "junk": pids[1]}}).json()
    assert res["correct"] == 1 and res["total"] == 2 and set(res["answers"]) == {right, wrong}
    assert c.post(f"/api/rooms/{code}/guesses", json={"guesser_id": "nope", "guesses": {}}).status_code == 403
    lb = c.get(f"/api/rooms/{code}/leaderboard").json()
    assert lb["players_who_guessed"] == 1 and lb["best_guessers"] == [{"name": "A", "correct": 1, "total": 2}]
    assert sum(r["total"] for r in lb["most_recognisable"]) == 2

    bt = c.get(f"/api/blind/{ids[0]}").json()
    assert all(o["option"] not in ids for o in bt["options"])
    own_tok = token("opt", ids[0], ids[0])
    assert c.post(f"/api/blind/{ids[0]}", json={"trial": bt["trial"], "picked": own_tok}).json()["chose_own"]
    assert c.post(f"/api/blind/{ids[0]}", json={"trial": "x.y", "picked": own_tok}).status_code == 422

    t = c.post(f"/api/readings/{ids[0]}/tipi", json={"answers": [4] * 10}).json()
    assert t["self_report"]["openness"] == 50
    assert c.post(f"/api/readings/{ids[0]}/rating", json={"stars": 4}).status_code == 200

    v = c.get("/api/validation").json()
    assert v["blind_test"]["trials"] >= 1
    assert v["guess_game"]["guesses"] >= 2
    assert v["grounding"]["citations_dropped"] > 0


def test_unknown_room():
    assert c.get("/api/rooms/ZZZZ").status_code == 404
    assert c.post("/api/readings", data={"name": "a", "text": SONGS, "room": "ZZZZ"}).status_code == 404


def test_rate_limit(monkeypatch):
    from devana import main
    monkeypatch.setattr(main.config, "MOCK", False)
    monkeypatch.setattr(main, "RATE_LIMIT", (2, 3600))
    main._calls.clear()
    req = type("R", (), {"client": type("C", (), {"host": "1.2.3.4"})()})()
    main.rate_limit(req); main.rate_limit(req)
    import pytest
    with pytest.raises(main.HTTPException) as e:
        main.rate_limit(req)
    assert e.value.status_code == 429


def test_extract_screenshots():
    r = c.post("/api/extract", files=[("images", ("a.png", b"x", "image/png")), ("images", ("b.png", b"y", "image/png"))])
    assert r.status_code == 200 and "Mock Artist - Screenshot Song" in r.json()["text"]
    assert c.post("/api/extract", files=[("images", ("a.txt", b"x", "text/plain"))]).status_code == 415


def test_spotify_routes_without_login():
    assert c.get("/api/spotify/playlists").status_code == 401
    r = c.get("/spotify/login", follow_redirects=False)
    assert r.status_code == 307 and "accounts.spotify.com/authorize" in r.headers["location"]
    assert c.get("/callback?error=access_denied", follow_redirects=False).headers["location"].endswith("error=denied")
    assert c.get("/callback?code=x&state=bogus", follow_redirects=False).headers["location"].endswith("error=failed")


def test_delete_and_export():
    rid = make("Temp")["id"]
    other = make("Other")["id"]
    bt = c.get(f"/api/blind/{rid}").json()
    c.post(f"/api/blind/{rid}", json={"trial": bt["trial"], "picked": bt["options"][0]["option"]})
    c.post(f"/api/readings/{rid}/tipi", json={"answers": [5] * 10})
    csv = c.get("/api/validation/export.csv").text
    assert csv.startswith("kind,") and rid in csv and "Temp" not in csv
    assert c.delete(f"/api/readings/{rid}").status_code == 200
    assert c.get(f"/api/readings/{rid}").status_code == 404
    assert rid not in c.get("/api/validation/export.csv").text


def test_optional_questions_flag():
    r = c.post("/api/readings", data={"name": "Q", "text": SONGS, "q1": "In the gym"}).json()
    assert r["reading"]["used_questions"] is True
    assert make("NoQ")["reading"]["used_questions"] is False


def test_ai_failure_is_friendly(monkeypatch):
    from devana import llm, main
    monkeypatch.setattr(main.config, "MOCK", False)
    monkeypatch.setattr(llm.config, "MOCK", False)
    def boom(*a, **k):
        raise RuntimeError("network down")
    monkeypatch.setattr(llm, "_chat_json_once", boom)
    main._calls.clear()
    r = c.post("/api/readings", data={"name": "E", "text": SONGS})
    assert r.status_code == 502 and "moment" in r.json()["detail"]


def test_slow_reading_does_not_block_others(monkeypatch):
    """While one AI reading is running, other requests must still be answered."""
    import asyncio
    import threading
    import httpx
    from devana import llm, main
    started, release = threading.Event(), threading.Event()
    real = llm.make_reading

    def slow(*a, **k):
        started.set()
        assert release.wait(5), "other requests were blocked by the reading"
        return real(*a, **k)
    monkeypatch.setattr(llm, "make_reading", slow)

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as c:
            task = asyncio.create_task(c.post("/api/readings", data={"name": "Slow", "sample": "Sad indie"}))
            while not started.is_set():
                await asyncio.sleep(0.01)
            assert (await c.get("/api/info")).status_code == 200
            assert not task.done()
            release.set()
            assert (await task).status_code == 200
    asyncio.run(run())
