"""Rendu image : plans, caméra toujours en mouvement, effets, sous-titres mot par mot.
Écrit des images BGRA brutes dans ffmpeg. Mesure aussi le mouvement réel (QC)."""
import math
import subprocess
import cairo
import numpy as np
from . import draw as d

W, H, FPS = d.W, d.H, 30
ZOOM = {"large": 1.06, "moyen": 1.45, "serre": 2.1}
CAMS = ["push", "pull", "pan_g", "pan_d", "orbite", "monte"]


def ease(u):
    return u * u * (3 - 2 * u)


def _heure(h, dt):
    try:
        hh, mm, ss = [int(x) for x in h.split(":")]
    except ValueError:
        return h
    s = (hh * 3600 + mm * 60 + ss + int(dt)) % 86400
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


class Rendu:
    def __init__(self, plans, mots, duree, coups_t, t_twist, fin_texte, fin_t):
        self.plans, self.mots, self.duree = plans, mots, duree
        self.coups_t, self.t_twist = coups_t, t_twist
        self.fin_texte, self.fin_t = fin_texte, fin_t

    # enveloppe des coups, synchronisée avec le son
    def coups_env(self, t):
        e = 0.0
        for h in self.coups_t:
            if 0 <= t - h < 0.5:
                e = max(e, math.exp(-(t - h) * 10))
        return e

    def plan_a(self, t):
        for p in self.plans:
            if p["debut"] <= t < p["fin"]:
                return p
        return self.plans[-1]

    def scene(self, ctx, pl, t, ts):
        nom = pl["scene"]; p = pl.get("p", {})
        u = min(1.0, ts / max(pl["fin"] - pl["debut"], 1e-3))
        overlay = None
        k = self.coups_env(t)
        if nom == "couloir":
            fig = None
            if p.get("figure"):
                a, b = p.get("avance", [0, 0])
                fig = (a + (b - a) * ease(u), p["figure"])
            d.couloir(ctx, t, figure=fig, porte_ouverte=p.get("porte_ouverte"))
            if p.get("cctv"):
                h = _heure(p.get("heure", "03:16:00"), ts)
                overlay = lambda c: d.cctv(c, t, h, p.get("rembobine", False))
        elif nom == "telephone":
            fig = (0.2 + 0.3 * u, "marche") if p.get("rembobine") else None
            sens = -9 if p.get("rembobine") else 1
            h = _heure(p.get("heure", "03:17:00"), ts * sens)
            d.telephone(ctx, t, lambda c, tt: d.couloir(c, tt, figure=fig), h, p.get("rembobine", False))
        elif nom == "chambre":
            d.chambre(ctx, t, heure=p.get("heure", "03:17"), pull_sur_chaise=p.get("pull", True),
                      coups=p.get("coups", 0) * k, ecran=p.get("ecran", 0))
        elif nom == "porte_entree":
            d.porte_entree(ctx, t, coups=p.get("coups", 0) * k, pieds=p.get("pieds", False),
                           judas=p.get("judas", False))
        else:
            d.SCENES[nom](ctx, t)
        return overlay

    def camera(self, ctx, pl, t, ts):
        dur = max(pl["fin"] - pl["debut"], 1e-3)
        u = ease(min(1.0, ts / dur))
        z = ZOOM.get(pl.get("cadre", "large"), 1.06)
        fx, fy = d.FOCUS.get(pl["scene"], {}).get(pl.get("focus", "centre"), (W / 2, H / 2))
        if pl.get("cadre", "large") == "large":
            fx, fy = (fx + W / 2) / 2, (fy + H / 2) / 2
        cam = pl.get("cam", "push"); rot = 0.0; dx = dy = 0.0
        if cam == "push":
            z *= 1 + 0.2 * u
        elif cam == "pull":
            z *= 1.2 - 0.2 * u
        elif cam == "pan_g":
            dx = 150 * (1 - 2 * u); z *= 1.12
        elif cam == "pan_d":
            dx = -150 * (1 - 2 * u); z *= 1.12
        elif cam == "monte":
            dy = 170 * (1 - 2 * u); z *= 1.12
        elif cam == "orbite":
            rot = 0.08 * (u - 0.5); z *= 1.08 + 0.1 * u
        # caméra à l'épaule permanente
        dx += 7 * math.sin(t * 1.3) + 3 * math.sin(t * 3.7)
        dy += 6 * math.sin(t * 1.1 + 1) + 3 * math.sin(t * 2.9)
        rot += 0.004 * math.sin(t * 0.9)
        hw, hh = W / (2 * z), H / (2 * z)
        fx = min(max(fx + dx / z, hw), W - hw); fy = min(max(fy + dy / z, hh), H - hh)
        ctx.translate(W / 2, H / 2); ctx.rotate(rot); ctx.scale(z, z); ctx.translate(-fx, -fy)

    def mot_a(self, t):
        for m in self.mots:
            if m["debut"] <= t < m["fin"]:
                return m
        return None

    def frame(self, surf, ctx, i):
        t = i / FPS
        pl = self.plan_a(t); ts = t - pl["debut"]
        ctx.save()
        self.camera(ctx, pl, t, ts)
        overlay = self.scene(ctx, pl, t, ts)
        ctx.restore()
        if overlay:
            overlay(ctx)
        surf.flush()   # mesure du mouvement AVANT grain et sous-titres (honnête)
        self._sample = np.frombuffer(surf.get_data(), dtype=np.uint8).reshape(H, W, 4)[::24, ::24, 1].astype(np.int16)
        cut = ts < 2 / FPS and pl["debut"] > 0
        d.post(ctx, t, i, flicker=0.35 if cut else 0.0)
        if self.t_twist and 0 <= t - self.t_twist < 0.6:   # twist : flash rouge + glitch
            a = 0.55 * (1 - (t - self.t_twist) / 0.6)
            ctx.set_source_rgba(*d.ACCENT, a); ctx.paint()
            snap = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
            c2 = cairo.Context(snap); c2.set_source_surface(surf); c2.paint()
            rnd = np.random.default_rng(i)
            for _ in range(7):
                y = int(rnd.integers(0, H - 120)); hh = int(rnd.integers(20, 120)); dx = int(rnd.integers(-60, 60))
                ctx.save(); ctx.rectangle(0, y, W, hh); ctx.clip()
                ctx.set_source_surface(snap, dx, 0); ctx.paint(); ctx.restore()
        m = self.mot_a(t)
        if m and t < self.fin_t:
            age = t - m["debut"]
            pop = 1.0 + 0.22 * max(0.0, 1 - age / 0.12)
            d.sous_titre(ctx, m["mot"], m["cle"], pop)
        if t >= self.fin_t:
            age = t - self.fin_t
            pop = 1.0 + 0.15 * max(0.0, 1 - age / 0.2)
            d.sous_titre(ctx, self.fin_texte, True, pop, y=960)

    def run(self, chemin_video, apercu=None):
        n = int(self.duree * FPS)
        if apercu:
            n = min(n, int(apercu * FPS))
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        ctx = cairo.Context(surf)
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra",
                               "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset",
                               "medium", "-crf", "24", "-maxrate", "7M", "-bufsize", "14M", "-pix_fmt", "yuv420p", chemin_video],
                              stdin=subprocess.PIPE)
        prev = None; immobile = 0; max_immobile = 0; diffs = []; ou = 0
        for i in range(n):
            ctx.set_operator(cairo.OPERATOR_SOURCE); ctx.set_source_rgb(0, 0, 0); ctx.paint()
            ctx.set_operator(cairo.OPERATOR_OVER)
            self.frame(surf, ctx, i)
            surf.flush()
            buf = surf.get_data()
            ff.stdin.write(bytes(buf))
            a = self._sample
            if prev is not None:
                dv = float(np.abs(a - prev).mean()); diffs.append(dv)
                immobile = immobile + 1 if dv < 0.5 else 0
                if immobile > max_immobile:
                    max_immobile, ou = immobile, round(i / FPS, 2)
            prev = a
            if i % 300 == 0:
                print(f"  image {i}/{n}", flush=True)
        ff.stdin.close(); ff.wait()
        return {"images": n, "immobile_max_s": round(max_immobile / FPS, 2), "immobile_fin_a_s": ou,
                "mouvement_moyen": round(float(np.mean(diffs)) if diffs else 0, 3),
                "mouvement_min": round(float(np.min(diffs)) if diffs else 0, 3)}
