"""Ten-Item Personality Inventory (Gosling, Rentfrow & Swann, 2003), free for non-commercial use.
Answers are 1-7. Returns Big Five scores rescaled to 0-100 to match the model's estimates."""

ITEMS = [
    "Extraverted, enthusiastic.",
    "Critical, quarrelsome.",
    "Dependable, self-disciplined.",
    "Anxious, easily upset.",
    "Open to new experiences, complex.",
    "Reserved, quiet.",
    "Sympathetic, warm.",
    "Disorganized, careless.",
    "Calm, emotionally stable.",
    "Conventional, uncreative.",
]
# (trait, item index, item index reversed)
_KEY = {
    "extraversion": (0, 5),
    "agreeableness": (6, 1),
    "conscientiousness": (2, 7),
    "neuroticism": (3, 8),  # TIPI scores emotional stability; we report its inverse, neuroticism
    "openness": (4, 9),
}


def score(answers):
    if len(answers) != 10 or any(not (1 <= int(a) <= 7) for a in answers):
        raise ValueError("TIPI needs 10 answers between 1 and 7")
    a = [int(x) for x in answers]
    out = {}
    for trait, (pos, rev) in _KEY.items():
        raw = (a[pos] + (8 - a[rev])) / 2  # 1..7
        out[trait] = round((raw - 1) / 6 * 100)
    return out
