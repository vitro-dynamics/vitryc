"""Scalar lift; Q is an ordered matrix, so mixed coefficient is Qij+Qji."""

import numpy as np
from itertools import combinations
from math import exp, erf, sqrt, pi

N = 6
sets = [s for k in range(N + 1) for s in combinations(range(N), k)]
D = np.array([[float(j in s) for j in range(N)] for s in sets])
A = 1 + N + N * (N - 1) // 2


def phi(x):
    return exp(-x * x / 2) / sqrt(2 * pi)


def cdf(x):
    return (1 + erf(x / sqrt(2))) / 2


def gel(x):
    return x * cdf(x)


class Jet:
    def __init__(self, c, l, q, r, lo, hi, b):
        self.c, self.l, self.q, self.r, self.b = c, l, q, r, b
        self.L = float(abs(l).sum())
        self.Q = float(abs(q).sum())
        # Intersect an independent interval enclosure and polynomial +/- remainder.
        self.lo = max(lo, c - self.L - self.Q - r)
        self.hi = min(hi, c + self.L + self.Q + r)
        # Real-arithmetic triangle bound, not directed machine rounding.
        self.r = min(r, max(abs(self.lo - c), abs(self.hi - c)) + self.L + self.Q)

    @classmethod
    def source(cls, j, h):
        return cls(
            1.0,
            -h * np.eye(N)[j],
            np.zeros((N, N)),
            0.0,
            1.0 - h,
            1.0,
            1.0 - h * D[:A, j],
        )

    def __add__(x, y):
        if isinstance(y, Jet):
            return Jet(
                x.c + y.c,
                x.l + y.l,
                x.q + y.q,
                x.r + y.r,
                x.lo + y.lo,
                x.hi + y.hi,
                x.b + y.b,
            )
        return Jet(x.c + y, x.l, x.q, x.r, x.lo + y, x.hi + y, x.b + y)

    __radd__ = __add__

    def __neg__(x):
        return x * (-1.0)

    def __sub__(x, y):
        return x + (-y)

    def __rsub__(x, y):
        return (-x) + y

    def __mul__(x, y):
        if not isinstance(y, Jet):
            return Jet(
                x.c * y,
                x.l * y,
                x.q * y,
                x.r * abs(y),
                min(x.lo * y, x.hi * y),
                max(x.lo * y, x.hi * y),
                x.b * y,
            )
        q = x.c * y.q + y.c * x.q + np.outer(x.l, y.l)
        tail = x.L * y.Q + x.Q * (y.L + y.Q)
        r = tail + x.r * (abs(y.c) + y.L + y.Q + y.r) + y.r * (abs(x.c) + x.L + x.Q)
        z = [u * v for u in (x.lo, x.hi) for v in (y.lo, y.hi)]
        lo = 0.0 if x is y and x.lo <= 0 <= x.hi else min(z)
        return Jet(x.c * y.c, x.c * y.l + y.c * x.l, q, r, lo, max(z), x.b * y.b)

    __rmul__ = __mul__

    def smooth(x, f, d1, d2, m3, lo, hi):
        q = d1 * x.q + 0.5 * d2 * np.outer(x.l, x.l)
        # delta=Lpoly+Qpoly+R; discard delta^2-Lpoly^2 and Taylor's third-order tail
        u = x.Q + x.r
        t = min(x.L + u, max(abs(x.lo - x.c), abs(x.hi - x.c)))
        r = abs(d1) * x.r + abs(d2) * u * (2 * x.L + u) / 2 + m3 * t**3 / 6
        return Jet(f(x.c), d1 * x.l, q, r, lo, hi, np.array([f(v) for v in x.b]))

    def predictions(x):
        lin = x.c + D @ x.l
        quad = lin + np.einsum("ni,ij,nj->n", D, x.q, D)
        s = x.b[1 : N + 1] - x.b[0]
        discrete = x.b[0] + D @ s
        pairs = discrete.copy()
        for k, (i, j) in enumerate(sets[N + 1 : A], N + 1):
            pairs += (x.b[k] - x.b[0] - s[i] - s[j]) * D[:, i] * D[:, j]
        return np.stack([lin, quad, discrete, pairs])


def unary(x, op):
    f = {
        "exp": exp,
        "inv": lambda v: 1 / v,
        "rsqrt": lambda v: 1 / sqrt(v),
        "gelu": gel,
        "relu": lambda v: max(0.0, v),
    }[op]
    if not isinstance(x, Jet):
        return f(x)
    a, b, c = x.lo, x.hi, x.c
    if op == "relu":
        if a >= 0:
            return x
        if b <= 0:
            return x * 0.0
        # At zero choose the zero branch. Across a kink cover the missed branch.
        p = x if c > 0 else x * 0.0
        err = x.r + max(0.0, -a) if c > 0 else b
        return Jet(p.c, p.l, p.q, err, 0.0, b, np.maximum(x.b, 0.0))
    if op == "exp":
        return x.smooth(f, exp(c), exp(c), exp(b), exp(a), exp(b))
    if op == "gelu":
        # |g'''|=|(x^3-4x)phi(x)| <= max |x|^3 phi + 4 max |x| phi < 1.5
        return x.smooth(
            f, cdf(c) + c * phi(c), (2 - c * c) * phi(c), 1.5, min(0.0, a), max(0.0, b)
        )
    assert a > 0
    if op == "inv":
        return x.smooth(f, -(c**-2), 2 * c**-3, 6 * a**-4, 1 / b, 1 / a)
    return x.smooth(f, -0.5 * c**-1.5, 0.75 * c**-2.5, 15 / 8 * a**-3.5, f(b), f(a))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def mv(w, x):
    return [dot(x, row) for row in w]


def ln(x):
    mu = sum(x) * (1.0 / len(x))
    y = [v - mu for v in x]
    norm = unary(sum(v * v for v in y) * (1 / len(x)) + 0.01, "rsqrt")
    return [v * norm for v in y]


def params(seed):
    rng = np.random.default_rng(seed)

    def mat(n=4):
        return (rng.standard_normal((n, 4)) * 0.5).tolist()

    return (mat(N), mat(N), mat(1)[0], mat(), mat(), mat(), mat(), mat(), mat(1)[0])


def block(g, w, activation):
    pos, src, q, K, V, U, G, O, out = w
    tokens = [[a + 2 * t * b for a, b in zip(p, s)] for p, s, t in zip(pos, src, g)]
    weights = [unary(dot(q, mv(K, x)) * 0.5, "exp") for x in tokens]
    inv = unary(sum(weights), "inv")
    vals = [mv(V, x) for x in tokens]
    y = [res + dot(weights, col) * inv for res, col in zip(q, zip(*vals))]
    z = ln(y)
    mlp = [unary(v, activation) * u for v, u in zip(mv(G, z), mv(U, z))]
    return dot(out, [v + b for v, b in zip(y, mv(O, mlp))])


def direct(g, w, activation):
    # Plain vectorized reference, shape (masks,N); no lifted operators.
    pos, src, q, K, V, U, G, O, out = map(np.asarray, w)
    x = pos + 2 * g[:, :, None] * src
    scores = x @ K.T @ q / 2
    weights = np.exp(scores - scores.max(axis=1, keepdims=True))
    weights /= weights.sum(axis=1, keepdims=True)
    y = q + np.einsum("bn,bnd->bd", weights, x @ V.T)
    z = (y - y.mean(axis=1, keepdims=True)) / np.sqrt(
        y.var(axis=1, keepdims=True) + 0.01
    )
    h = z @ G.T
    h = (
        np.maximum(0, h)
        if activation == "relu"
        else h * (1 + np.vectorize(erf)(h / np.sqrt(2))) / 2
    )
    return (y + ((z @ U.T) * h) @ O.T) @ out
