"""Bande-son 100 % procédurale (aucun fichier externe, aucun droit d'auteur) :
nappe sombre, battements de cœur, montée, impacts, coups, vibration, rembobinage."""
import numpy as np

SR = 44100
rng = np.random.default_rng(17)


def _lp(x, k):
    """Passe-bas simple (moyenne glissante)."""
    k = max(1, int(k))
    return np.convolve(x, np.ones(k) / k, mode="same")


def _env(n, a, r):
    e = np.ones(n)
    na, nr = int(a * SR), int(r * SR)
    if na:
        e[:na] = np.linspace(0, 1, na)
    if nr:
        e[-nr:] *= np.linspace(1, 0, nr)
    return e


def coup(n_s=0.32):
    n = int(n_s * SR); tt = np.arange(n) / SR
    body = np.sin(2 * np.pi * (95 + 40 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 18)
    click = _lp(rng.standard_normal(n), 6) * np.exp(-tt * 70)
    return (0.9 * body + 0.5 * click).astype(np.float32)


def coups3():
    out = np.zeros(int(1.4 * SR), dtype=np.float32)
    for i, d in enumerate([0.0, 0.42, 0.84]):
        c = coup(); s = int(d * SR)
        out[s:s + len(c)] += c * (1.0 if i < 2 else 1.15)
    return out


def vibre():
    n = int(0.9 * SR); tt = np.arange(n) / SR
    buzz = np.sign(np.sin(2 * np.pi * 150 * tt)) * 0.25
    gate = ((tt % 0.45) < 0.3).astype(float)
    return (_lp(buzz, 8) * gate * 0.6).astype(np.float32)


def rembobine():
    n = int(1.3 * SR); tt = np.arange(n) / SR
    f = 400 + 1800 * tt / tt[-1]
    chirp = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.15
    noise = _lp(rng.standard_normal(n), 3) * 0.12 * (0.5 + 0.5 * np.sin(2 * np.pi * 23 * tt))
    return ((chirp + noise) * _env(n, 0.05, 0.2)).astype(np.float32)


def boom():
    n = int(2.8 * SR); tt = np.arange(n) / SR
    f = 70 * np.exp(-tt * 1.4) + 28
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 1.3)
    hit = _lp(rng.standard_normal(n), 30) * np.exp(-tt * 6) * 2.5
    return (np.tanh((sub + hit) * 1.4) * 0.9).astype(np.float32)


def whoosh():
    n = int(0.45 * SR)
    x = _lp(rng.standard_normal(n), 14) * np.sin(np.linspace(0, np.pi, n)) ** 2
    return (x * 0.18).astype(np.float32)


SFX = {"coups3": coups3, "vibre": vibre, "rembobine": rembobine, "boom": boom}


def nappe(duree, tension, t_twist=None):
    """Drone grave dont l'intensité suit la courbe de tension."""
    n = int(duree * SR); tt = np.arange(n) / SR
    x = np.zeros(n)
    for f, a in [(55.0, .5), (65.41, .3), (82.41, .22), (110.0, .12), (51.9, .2)]:
        det = 1 + 0.004 * np.sin(2 * np.pi * 0.07 * tt + f)
        x += a * np.sin(2 * np.pi * f * det * tt)
    vent = _lp(rng.standard_normal(n), 220) * 2.2
    vent *= 0.6 + 0.4 * np.sin(2 * np.pi * 0.05 * tt)
    x = (x * 0.55 + vent * 0.45) * tension(tt)
    # cœur qui accélère avant le twist
    if t_twist:
        t0 = max(0.0, t_twist - 14)
        t_beat = t0
        while t_beat < t_twist - 0.7:
            u = (t_beat - t0) / max(1e-3, t_twist - t0)
            bpm = 68 + 60 * u
            for off, amp in [(0, 1.0), (0.17, 0.7)]:
                s = int((t_beat + off) * SR)
                m = int(0.16 * SR)
                if s + m < n:
                    b = np.arange(m) / SR
                    x[s:s + m] += amp * (0.35 + 0.5 * u) * np.sin(2 * np.pi * 52 * b) * np.exp(-b * 28)
            t_beat += 60 / bpm
        # silence brutal juste avant le twist
        a, b = int((t_twist - 0.6) * SR), int(t_twist * SR)
        x[a:b] *= np.linspace(1, 0, b - a) ** 2
    return x.astype(np.float32)


def mix(voix, segments, duree, cuts, sfx_events, t_twist=None):
    """voix: liste d'arrays ; segments: [(debut, fin)] ; renvoie stéréo float32."""
    n = int(duree * SR) + SR
    v = np.zeros(n, dtype=np.float32)
    for x, (a, _) in zip(voix, segments):
        s = int(a * SR); v[s:s + len(x)] += x[: max(0, n - s)]
    if np.abs(v).max() > 0:
        v = v / np.abs(v).max() * 0.92
    presence = _lp((np.abs(v) > 0.02).astype(float), int(0.25 * SR))

    def tension(tt):
        base = 0.22 + 0.55 * np.clip(tt / max(duree, 1), 0, 1)
        if t_twist:
            base = np.where(tt > t_twist, 0.75, base)
        return base

    m = nappe(n / SR, tension, t_twist)[:n] * 0.32
    m *= 1 - 0.55 * presence
    fx = np.zeros(n, dtype=np.float32)
    for c in cuts:
        w = whoosh(); s = int(max(0, c - 0.2) * SR); fx[s:s + len(w)] += w[: max(0, n - s)]
    for t, nom in sfx_events:
        x = SFX[nom](); s = int(t * SR); fx[s:s + len(x)] += x[: max(0, n - s)] * (0.55 if nom != "boom" else 0.8)
    out = v + m + fx
    out = np.tanh(out * 0.9)
    # légère largeur stéréo sur la nappe
    st = np.stack([out, out], axis=1)
    st[:, 0] += 0.04 * np.roll(m, 300); st[:, 1] -= 0.04 * np.roll(m, 300)
    return st[: int(duree * SR)].astype(np.float32)
