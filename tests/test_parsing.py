from devana.parsing import parse_tracks


def test_formats():
    text = """1. Phoebe Bridgers - Motion Sickness
    2) Skinny Love by Bon Iver
    Mitski — Nobody 3:12
    Video Games\tLana Del Rey
    Bloodbuzz Ohio, The National
    # comment
    Mitski - Nobody
    Just A Title"""
    t = parse_tracks(text)
    assert t[0] == {"title": "Motion Sickness", "artist": "Phoebe Bridgers"}
    assert t[1] == {"title": "Skinny Love", "artist": "Bon Iver"}
    assert t[2] == {"title": "Nobody", "artist": "Mitski"}
    assert t[3] == {"title": "Video Games", "artist": "Lana Del Rey"}
    assert t[4] == {"title": "Bloodbuzz Ohio", "artist": "The National"}
    assert t[5] == {"title": "Just A Title", "artist": ""}
    assert len(t) == 6  # duplicate and comment dropped


def test_limit():
    assert len(parse_tracks("\n".join(f"A{i} - S{i}" for i in range(500)), limit=50)) == 50
