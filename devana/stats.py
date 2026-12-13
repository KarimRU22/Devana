"""Tiny dependency-free statistics for the validation page."""
from math import comb, sqrt


def binomial_p_greater(k: int, n: int, p: float) -> float:
    """One-sided P(X >= k) for X ~ Bin(n, p): how likely this many hits are by pure chance."""
    if n == 0:
        return 1.0
    return min(1.0, sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1)))


def pearson(xs, ys):
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sx = sqrt(sum((x - mx) ** 2 for x in xs))
    sy = sqrt(sum((y - my) ** 2 for y in ys))
    if sx == 0 or sy == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)
