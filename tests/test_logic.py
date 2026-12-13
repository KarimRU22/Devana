from devana import llm, stats, tipi
from devana.parsing import parse_tracks


def test_grounding_drops_invented_songs():
    tracks = parse_tracks("Bon Iver - Skinny Love\nMitski - Nobody\nQueen - Kashmir")
    reading = {"scenarios": [{"situation": "x", "prediction": "y",
                              "evidence": ["Skinny Love — Bon Iver", "nobody", "Made Up — Nobody Real"]}]}
    out = llm.ground_evidence(reading, tracks)
    assert out["scenarios"][0]["evidence"] == ["Skinny Love — Bon Iver", "Nobody — Mitski"]
    assert out["grounding"] == {"kept": 2, "dropped": 1}


def test_sanitize_clamps_and_fills():
    r = llm._sanitize({"traits": {"openness": {"score": 140}, "extraversion": 30}, "confidence": "very"})
    assert r["traits"]["openness"]["score"] == 100
    assert r["traits"]["extraversion"]["score"] == 30
    assert r["traits"]["neuroticism"]["score"] == 50
    assert r["confidence"] == "low"


def test_tipi_extremes():
    s = tipi.score([7, 1, 7, 1, 7, 1, 7, 1, 7, 1])
    assert s == {"extraversion": 100, "agreeableness": 100, "conscientiousness": 100,
                 "neuroticism": 0, "openness": 100}


def test_stats():
    assert abs(stats.binomial_p_greater(5, 10, 0.5) - 0.623) < 0.001
    assert stats.binomial_p_greater(0, 0, 0.5) == 1.0
    assert abs(stats.pearson([1, 2, 3], [2, 4, 6]) - 1) < 1e-9
    assert stats.pearson([1, 1, 1], [1, 2, 3]) is None


def test_redaction():
    from devana.parsing import redact_reading
    tracks = parse_tracks("Lana Del Rey - Video Games\nDrake, Future - Jumpman")
    r = redact_reading({"headline": "Video games addict", "identity": "Big lana del rey energy and FUTURE vibes",
                        "scenarios": [{"situation": "x", "prediction": "Hums Jumpman", "evidence": ["Jumpman"]}],
                        "traits": {"openness": {"score": 5, "why": "Drake fan"}}}, tracks)
    assert "Video" not in r["headline"] and "lana" not in r["identity"].lower() and "FUTURE" not in r["identity"]
    assert r["scenarios"] == [{"situation": "x", "prediction": "Hums ▇▇▇"}]
    assert r["traits"]["openness"]["why"] == "▇▇▇ fan"
