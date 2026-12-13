# Evaluation

## `discrimination.py`: are readings specific, or horoscopes?

1. Generate one reading per playlist (`--set easy|hard|all`, 6/6/12 playlists).
2. Redact every song title and artist name from the reading text (case-insensitive).
3. A separate model call (the judge) sees all playlists and all anonymous readings and matches them one-to-one.
4. Score = correct matches; chance = 1/N; one-sided binomial p-value vs chance.
5. Run it for the plain **baseline prompt** and **Devana's prompt** to see if the prompt rules help.

```bash
.venv/bin/python -m eval.discrimination --set all --rounds 2
```

Results are saved in `results/` with the date and version. Known limits:
- It measures *playlist specificity*, not *accuracy about a person*. The in-app blind test and TIPI
  comparison measure that, and they need real participants.
- The judge and the writer are the same model family, so they may share stylistic cues.
- Small n: 12–24 matches per run. Treat differences between prompts under ~20 points as noise.
