"""Automated Barnum test: are readings specific enough to identify their playlist?

For each prompt variant, make one reading per playlist, hide the songs, and ask a separate judge call to
match every reading to one of the playlists. Generic, horoscope-like readings can't be matched (chance =
1/N); specific ones can. Compares Devana's anti-Barnum prompt against a plain baseline prompt.

Usage: .venv/bin/python -m eval.discrimination [--rounds 2]
"""
import argparse
import json
import random
import time

from devana import config, llm
from devana.parsing import parse_tracks, track_label
from devana.samples import HARD_SET, SAMPLES
from devana.stats import binomial_p_greater

BASELINE = llm.SYSTEM.split("- Avoid Barnum statements")[0] + "- Write all text values in {language}.\n" + \
    "Return ONLY JSON" + llm.SYSTEM.split("Return ONLY JSON", 1)[1]

JUDGE = """You are given several music playlists (labelled P1..Pn) and several anonymous personality readings
(labelled R1..Rn), each written from exactly one playlist. Match every reading to the playlist it came from.
Each playlist is used exactly once. Return ONLY JSON: {"matches": {"R1": "P3", ...}}"""


def reading_text(r):
    sc = " ".join(s.get("prediction", "") for s in r.get("scenarios", []))
    return f'{r.get("headline")}. {r.get("identity")} {sc} Green flag: {r.get("green_flag")} Red flag: {r.get("red_flag")}'


def strip_song_names(text, tracks):
    """Case-insensitive redaction of titles and artists (v1 was case-sensitive and could leak)."""
    import re
    for t in tracks:
        for s in (t["title"], t["artist"]):
            if len(s) > 3:
                text = re.sub(re.escape(s), "▇▇", text, flags=re.I)
    return text


def run(variant_system, rounds, rng, SAMPLES):
    hits = total = 0
    for _ in range(rounds):
        names = list(SAMPLES)
        tracks = {n: parse_tracks(SAMPLES[n]) for n in names}
        orig = llm.SYSTEM
        llm.SYSTEM = variant_system
        try:
            readings = {n: llm.make_reading(tracks[n], seed=str(rng.random())) for n in names}
        finally:
            llm.SYSTEM = orig
        p_order = names[:]
        r_order = names[:]
        rng.shuffle(p_order)
        rng.shuffle(r_order)
        prompt = "PLAYLISTS\n" + "\n".join(
            f"P{i + 1}: " + "; ".join(track_label(t) for t in tracks[n]) for i, n in enumerate(p_order))
        prompt += "\n\nREADINGS (song names redacted)\n" + "\n".join(
            f"R{i + 1}: " + strip_song_names(reading_text(readings[n]), tracks[n]) for i, n in enumerate(r_order))
        out = llm._chat_json(JUDGE, prompt, max_tokens=300).get("matches", {})
        for i, n in enumerate(r_order):
            guess = out.get(f"R{i + 1}", "")
            try:
                ok = p_order[int(guess.strip("Pp")) - 1] == n
            except (ValueError, IndexError):
                ok = False
            hits += ok
            total += 1
    return hits, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--set", choices=["easy", "hard", "all"], default="hard",
                    help="easy = 6 different genres, hard = 6 similar mainstream playlists, all = both (12, chance 1/12)")
    args = ap.parse_args()
    if config.MOCK:
        raise SystemExit("Needs OPENAI_API_KEY (mock mode can't be evaluated)")
    rng = random.Random(7)
    SAMPLES = {"hard": HARD_SET, "easy": globals()["SAMPLES"], "all": {**globals()["SAMPLES"], **HARD_SET}}[args.set]
    chance = 1 / len(SAMPLES)
    results = {}
    for name, system in (("baseline prompt", BASELINE), ("devana prompt (anti-Barnum)", llm.SYSTEM)):
        t = time.time()
        k, n = run(system, args.rounds, rng, SAMPLES)
        results[name] = {"correct": k, "total": n, "accuracy": round(k / n, 3),
                         "p_value_vs_chance": float(f"{binomial_p_greater(k, n, chance):.2g}"), "seconds": round(time.time() - t)}
    print(json.dumps({"model": config.OPENAI_MODEL, "set": args.set, "playlists": len(SAMPLES), "chance": round(chance, 3),
                      "results": results}, indent=2))


if __name__ == "__main__":
    main()
