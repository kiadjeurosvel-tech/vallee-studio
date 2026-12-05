"""Moteur de dessin 2D (pycairo) – « Tu n'aurais pas dû ».
Noir & blanc + 1 couleur d'accent. Toutes les fonctions dessinent dans un
monde 1080x1920 ; t = temps en secondes (tout bouge en continu)."""
import math
import random
import cairo

W, H = 1080, 1920
ACCENT = (0.88, 0.14, 0.17)


def gris(v, a=1.0):
    return (v, v, v, a)


def rgba(ctx, c):
    if len(c) == 3:
        ctx.set_source_rgb(*c)
    else:
        ctx.set_source_rgba(*c)


def rrect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def glow(ctx, x, y, r, c, a):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, c[0], c[1], c[2], a)
    g.add_color_stop_rgba(1, c[0], c[1], c[2], 0)
    ctx.set_source(g)
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.fill()


# ---------------------------------------------------------------- silhouette
def silhouette(ctx, x, y, s, t, action="debout", pull=0.42, face=1):
    """Personnage sans visage. (x,y) = pieds. s = échelle (1 = 600 px)."""
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s * face, s)
    br = math.sin(t * 2.1) * 4            # respiration
    sway = math.sin(t * 0.9) * 0.02
    ph = t * 5.2                          # cycle de marche
    walk = action == "marche"
    leg = math.sin(ph) * 0.45 if walk else 0
    bob = abs(math.sin(ph)) * 10 if walk else 0
    ctx.rotate(sway)
    dark = (0.03, 0.03, 0.03)

    def limb(x0, y0, a1, l1, a2, l2, w, col):
        ctx.set_source_rgb(*col)
        ctx.set_line_width(w)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        x1 = x0 + math.sin(a1) * l1
        y1 = y0 + math.cos(a1) * l1
        x2 = x1 + math.sin(a1 + a2) * l2
        y2 = y1 + math.cos(a1 + a2) * l2
        ctx.move_to(x0, y0)
        ctx.line_to(x1, y1)
        ctx.line_to(x2, y2)
        ctx.stroke()

    hip = -300 - bob
    limb(-28, hip, leg, 150, max(0, -leg) * 0.8, 150, 62, dark)
    limb(28, hip, -leg, 150, max(0, leg) * 0.8, 150, 62, dark)
    # torse (pull)
    ctx.set_source_rgb(pull, pull, pull)
    ctx.move_to(-30, hip - 268 + br)
    ctx.curve_to(-70, hip - 262 + br, -92, hip - 250 + br, -94, hip - 215 + br)
    ctx.curve_to(-96, hip - 120, -80, hip - 20, -62, hip + 10)
    ctx.line_to(62, hip + 10)
    ctx.curve_to(80, hip - 20, 96, hip - 120, 94, hip - 215 + br)
    ctx.curve_to(92, hip - 250 + br, 70, hip - 262 + br, 30, hip - 268 + br)
    ctx.close_path()
    ctx.fill()
    # bras
    arm = -math.sin(ph) * 0.4 if walk else math.sin(t * 1.3) * 0.04
    if action == "frappe":
        k = (t * 3.0) % 1.0
        hit = math.sin(min(k, 0.5) * 2 * math.pi) if k < 0.5 else 0
        limb(-70, hip - 230, 0.15, 130, 0.1, 120, 46, (pull * .85,) * 3)
        limb(70, hip - 230, -2.3 + hit * 0.35, 130, -0.9, 110, 46, (pull * .85,) * 3)
    else:
        limb(-74, hip - 230, 0.12 + arm, 135, -0.15, 125, 46, (pull * .85,) * 3)
        limb(74, hip - 230, -0.12 - arm, 135, 0.15, 125, 46, (pull * .85,) * 3)
    # cou + tête sans visage
    ctx.set_source_rgb(*dark)
    ctx.rectangle(-14, hip - 290 + br, 28, 30)
    ctx.fill()
    ctx.save()
    ctx.translate(0, hip - 345 + br)
    ctx.rotate(math.sin(t * 0.7) * 0.06)
    ctx.scale(1, 1.18)
    ctx.arc(0, 0, 47, 0, 2 * math.pi)
    ctx.restore()
    ctx.fill()
    ctx.restore()


# ---------------------------------------------------------------- décors
def _lerp(a, b, u):
    return a + (b - a) * u


def couloir_geo():
    """Boîte en perspective à un point. Renvoie une fonction p(cote, z, h)
    cote=-1 mur gauche / +1 droit, z=0 (devant) .. 1 (fond), h=0 sol .. 1 plafond."""
    vx, vy = W / 2, 860
    fw, fh = 150, 300            # demi-largeur / hauteur du fond
    def proj(cote, z, h):
        u = 1 - 1 / (1 + 4.2 * z)          # profondeur perspective
        u = u / (1 - 1 / 5.2)
        xl = _lerp(W / 2 + cote * 640, vx + cote * fw, u)
        yfloor = _lerp(H + 140, vy + fh * 0.55, u)
        yceil = _lerp(-260, vy - fh * 0.45, u)
        return xl, _lerp(yfloor, yceil, h)
    return proj


def couloir(ctx, t, figure=None, flicker=True, porte_ouverte=None):
    """Couloir d'immeuble. figure = (avance 0..1, action)."""
    p = couloir_geo()
    ctx.set_source_rgb(0.03, 0.03, 0.03); ctx.paint()
    def quad(pts, src):
        ctx.move_to(*pts[0])
        for q in pts[1:]:
            ctx.line_to(*q)
        ctx.close_path(); ctx.set_source(src) if not isinstance(src, tuple) else ctx.set_source_rgb(*src); ctx.fill()
    # sol, plafond, murs
    a, b = p(-1, 0, 0), p(1, 0, 0); c, d = p(1, 1, 0), p(-1, 1, 0)
    g = cairo.LinearGradient(0, d[1], 0, a[1]); g.add_color_stop_rgb(0, .07, .07, .07); g.add_color_stop_rgb(1, .26, .26, .26)
    quad([a, b, c, d], g)
    a2, b2 = p(-1, 0, 1), p(1, 0, 1); c2, d2 = p(1, 1, 1), p(-1, 1, 1)
    quad([a2, b2, c2, d2], (0.05, 0.05, 0.05))
    for cote in (-1, 1):
        g = cairo.LinearGradient(p(cote, 0, 0)[0], 0, p(cote, 1, 0)[0], 0)
        g.add_color_stop_rgb(0, .30, .30, .30); g.add_color_stop_rgb(1, .07, .07, .07)
        quad([p(cote, 0, 0), p(cote, 1, 0), p(cote, 1, 1), p(cote, 0, 1)], g)
        # plinthe
        ctx.set_source_rgba(0, 0, 0, .6); ctx.set_line_width(5)
        ctx.move_to(*p(cote, 0, .04)); ctx.line_to(*p(cote, 1, .04)); ctx.stroke()
    quad([d, c, c2, d2], (0.015, 0.015, 0.015))
    # carrelage
    ctx.set_source_rgba(1, 1, 1, .045); ctx.set_line_width(2)
    for i in range(1, 8):
        u = i / 8
        ctx.move_to(*_proj_floor(p, -1 + 2 * u, 0)); ctx.line_to(*_proj_floor(p, -1 + 2 * u, 1)); ctx.stroke()
    for z in [0.05, .12, .2, .3, .42, .56, .72, .9]:
        ctx.move_to(*p(-1, z, 0)); ctx.line_to(*p(1, z, 0)); ctx.stroke()
    # portes
    portes = [(-1, .10, "4A"), (1, .26, "4B"), (-1, .48, "4C"), (1, .70, "4D")]
    for cote, z, lab in portes:
        z2 = z + .09
        pts = [p(cote, z, 0), p(cote, z2, 0), p(cote, z2, .72), p(cote, z, .72)]
        quad(pts, (0.12, 0.12, 0.12))
        ctx.move_to(*pts[0]); [ctx.line_to(*q) for q in pts[1:]]; ctx.close_path()
        ctx.set_source_rgb(0, 0, 0); ctx.set_line_width(max(2, 10 * (1 - z))); ctx.stroke()
        if porte_ouverte == lab:   # lumière qui sort de la porte entrouverte
            ctx.set_source_rgba(.9, .9, .9, .55)
            ctx.move_to(*pts[0]); ctx.line_to(*pts[3]); ctx.line_to(*p(cote, z + .03, .72)); ctx.line_to(*p(cote, z + .03, 0)); ctx.fill()
            fl = p(cote * .55, z + .02, 0)
            glow(ctx, fl[0], fl[1], 260 * (1 - z), (1, 1, 1), .12)
        # poignée
        hx, hy = p(cote, z2 - .015, .36)
        ctx.set_source_rgb(.55, .55, .55); ctx.arc(hx, hy, max(3, 11 * (1 - z)), 0, 6.3); ctx.fill()
        # plaque numéro
        nx, ny = p(cote, z + .045, .6)
        k = (pts[1][1] - pts[2][1]) / 900 + .05
        red = lab == "4B"
        if red:
            glow(ctx, nx, ny, 140 * k + 30, ACCENT, .45 + .15 * math.sin(t * 3))
        ctx.select_font_face("DejaVu Sans Mono", 0, 1); ctx.set_font_size(62 * k + 8)
        e = ctx.text_extents(lab)
        ctx.set_source_rgb(*(ACCENT if red else (.62, .62, .62)))
        ctx.move_to(nx - e.width / 2, ny + e.height / 2); ctx.show_text(lab)
    # plafonniers (le 2e clignote)
    for j, z in enumerate([.08, .3, .6]):
        on = 1.0
        if flicker and j == 1 and (math.sin(t * 23) + math.sin(t * 7.3)) > 1.25:
            on = .22
        l, r = p(-.35, z, .985), p(.35, z, .985)
        ctx.set_source_rgba(.95, .95, .95, .95 * on); ctx.set_line_width(max(3, 22 * (1 - z)))
        ctx.move_to(*l); ctx.line_to(*r); ctx.stroke()
        fl, fr = p(-.9, z + .08, 0), p(.9, z + .08, 0)
        cone = cairo.LinearGradient(0, l[1], 0, fl[1])
        cone.add_color_stop_rgba(0, 1, 1, 1, .14 * on); cone.add_color_stop_rgba(1, 1, 1, 1, .02 * on)
        ctx.set_source(cone)
        ctx.move_to(*l); ctx.line_to(*r); ctx.line_to(*fr); ctx.line_to(*fl); ctx.fill()
    if figure:
        av, action = figure
        z = .30 - .22 * av
        fx, fy = _proj_floor(p, .35 - .5 * av, z)
        h = p(1, z, 0)[1] - p(1, z, 1)[1]
        silhouette(ctx, fx, fy, h / 1150, t, action, pull=0.30)


def _proj_floor(p, xn, z):
    """Point du sol : xn -1 (mur gauche) .. 1 (mur droit)."""
    l, r = p(-1, z, 0), p(1, z, 0)
    return _lerp(l[0], r[0], (xn + 1) / 2), l[1]


def chambre(ctx, t, heure="03:17", pull_sur_chaise=True, coups=0.0, ecran=0.0):
    ctx.set_source_rgb(0.06, 0.06, 0.06)
    ctx.paint()
    # fenêtre + lune
    wx, wy = 640, 360
    ctx.set_source_rgb(0.55, 0.55, 0.58)
    ctx.rectangle(wx, wy, 340, 520); ctx.fill()
    glow(ctx, wx + 230, wy + 140, 160, (1, 1, 1), 0.7)
    ctx.set_source_rgb(0.03, 0.03, 0.03)
    ctx.set_line_width(22)
    ctx.rectangle(wx, wy, 340, 520); ctx.stroke()
    ctx.move_to(wx + 170, wy); ctx.line_to(wx + 170, wy + 520); ctx.stroke()
    ctx.move_to(wx, wy + 260); ctx.line_to(wx + 340, wy + 260); ctx.stroke()
    # rideau qui ondule
    ctx.set_source_rgba(0.12, 0.12, 0.12, 0.92)
    ctx.move_to(wx - 40, wy - 40)
    for i in range(0, 41):
        yy = wy - 40 + i * 15
        ctx.line_to(wx + 70 + math.sin(t * 1.4 + i * 0.35) * 22, yy)
    ctx.line_to(wx - 40, wy + 560); ctx.close_path(); ctx.fill()
    # rayon de lune + poussière
    ray = cairo.LinearGradient(wx, wy, 300, 1500)
    ray.add_color_stop_rgba(0, 1, 1, 1, 0.16)
    ray.add_color_stop_rgba(1, 1, 1, 1, 0)
    ctx.set_source(ray)
    ctx.move_to(wx + 80, wy); ctx.line_to(wx + 340, wy + 520); ctx.line_to(560, 1700); ctx.line_to(80, 1450)
    ctx.fill()
    rnd = random.Random(7)
    for _ in range(70):
        px = rnd.uniform(150, 950) + math.sin(t * 0.3 + _) * 30
        py = (rnd.uniform(400, 1600) - t * 18 * rnd.uniform(.5, 1.5)) % 1300 + 400
        ctx.set_source_rgba(1, 1, 1, rnd.uniform(.08, .35))
        ctx.arc(px, py, rnd.uniform(1.5, 4), 0, 6.3); ctx.fill()
    # porte de chambre (gauche) – tremble si coups
    sh = math.sin(t * 60) * 6 * coups
    ctx.set_source_rgb(0.14, 0.14, 0.14)
    ctx.rectangle(70 + sh, 420, 300, 880); ctx.fill()
    ctx.set_source_rgb(0.03, 0.03, 0.03); ctx.set_line_width(14)
    ctx.rectangle(70 + sh, 420, 300, 880); ctx.stroke()
    ctx.set_source_rgb(0.5, 0.5, 0.5)
    ctx.arc(330 + sh, 880, 14, 0, 6.3); ctx.fill()
    if coups > 0:
        ctx.set_source_rgba(1, 1, 1, 0.65 * coups)
        ctx.rectangle(70, 1300, 300, 10); ctx.fill()
        ctx.set_source_rgba(0, 0, 0, 0.95)
        ctx.rectangle(150, 1300, 50, 10); ctx.fill(); ctx.rectangle(240, 1300, 50, 10); ctx.fill()
    # chaise + pull
    ctx.set_source_rgb(0.02, 0.02, 0.02)
    ctx.rectangle(470, 980, 22, 420); ctx.fill()
    ctx.rectangle(470, 1180, 200, 22); ctx.fill()
    ctx.rectangle(650, 1180, 22, 220); ctx.fill()
    ctx.rectangle(478, 1202, 14, 200); ctx.fill()
    if pull_sur_chaise:
        ctx.set_source_rgb(0.42, 0.42, 0.42)
        ctx.move_to(460, 1000); ctx.curve_to(520, 980, 540, 1120, 500, 1260)
        ctx.line_to(470, 1260); ctx.curve_to(450, 1150, 445, 1040, 460, 1000); ctx.fill()
    # lit + toi (silhouette allongée)
    ctx.set_source_rgb(0.20, 0.20, 0.20)
    rrect(ctx, 60, 1480, 980, 300, 30); ctx.fill()
    ctx.set_source_rgb(0.32, 0.32, 0.32)
    ctx.move_to(240, 1500)
    for i in range(0, 11):
        ctx.line_to(240 + i * 78, 1470 + math.sin(t * 1.9 + i) * 8 - math.sin(t * 2.1) * 6)
    ctx.line_to(1040, 1640); ctx.line_to(240, 1640); ctx.close_path(); ctx.fill()
    ctx.set_source_rgb(0.02, 0.02, 0.02)
    ctx.save(); ctx.translate(160, 1500); ctx.scale(1.15, 1); ctx.arc(0, 0, 62, 0, 6.3); ctx.restore(); ctx.fill()
    # réveil rouge
    ctx.set_source_rgb(0.03, 0.03, 0.03)
    rrect(ctx, 620, 1080, 240, 120, 14); ctx.fill()
    glow(ctx, 740, 1140, 160, ACCENT, 0.25)
    ctx.set_source_rgb(*ACCENT)
    ctx.select_font_face("DejaVu Sans Mono", 0, 1); ctx.set_font_size(78)
    ctx.move_to(642, 1170); ctx.show_text(heure)
    if ecran > 0:  # lueur du téléphone
        glow(ctx, 330, 1430, 380, (1, 1, 1), 0.45 * ecran)


def telephone(ctx, t, contenu, heure="03:16:42", rembobine=False):
    """Vue subjective : main qui tient le téléphone, flux caméra à l'écran."""
    ctx.set_source_rgb(0.02, 0.02, 0.02)
    ctx.paint()
    glow(ctx, W / 2, 900, 900, (1, 1, 1), 0.10)
    sx, sy, sw, sh = 180, 330, 720, 1300
    tilt = math.sin(t * 0.8) * 0.015
    ctx.save()
    ctx.translate(W / 2, 1000); ctx.rotate(tilt); ctx.translate(-W / 2, -1000)
    ctx.set_source_rgb(0.08, 0.08, 0.08)
    rrect(ctx, sx - 30, sy - 60, sw + 60, sh + 150, 70); ctx.fill()
    ctx.save()
    rrect(ctx, sx, sy, sw, sh, 36); ctx.clip()
    ctx.translate(sx, sy); ctx.scale(sw / W, sh / H)
    contenu(ctx, t)
    cctv(ctx, t, heure, rembobine)
    ctx.restore()
    # main (silhouette)
    ctx.set_source_rgb(0.0, 0.0, 0.0)
    ctx.move_to(60, 1960); ctx.curve_to(90, 1600, 140, 1450, 200, 1380)
    ctx.curve_to(240, 1350, 260, 1420, 230, 1500); ctx.curve_to(260, 1600, 330, 1700, 420, 1960)
    ctx.fill()
    ctx.move_to(1020, 1960); ctx.curve_to(990, 1700, 960, 1560, 930, 1480)
    for i in range(3):
        yy = 1250 + i * 95
        ctx.curve_to(870, yy + 60, 880, yy - 10, 930, yy)
    ctx.line_to(1080, 1300); ctx.line_to(1080, 1960); ctx.fill()
    ctx.restore()


def cctv(ctx, t, heure, rembobine=False):
    ctx.set_source_rgba(1, 1, 1, 0.05)
    for y in range(0, H, 8):
        ctx.rectangle(0, y + (t * 40) % 8, W, 2)
    ctx.fill()
    if rembobine:
        ctx.set_source_rgba(1, 1, 1, 0.25)
        for i in range(3):
            yy = (t * 900 + i * 700) % H
            ctx.rectangle(0, yy, W, 26)
        ctx.fill()
    ctx.select_font_face("DejaVu Sans Mono", 0, 1)
    ctx.set_font_size(54)
    ctx.set_source_rgba(1, 1, 1, 0.9)
    ctx.move_to(50, 110); ctx.show_text("CAM 01  COULOIR 4E")
    ctx.move_to(50, H - 80); ctx.show_text(("◀◀ " if rembobine else "") + heure)
    if int(t * 2) % 2 == 0:
        ctx.set_source_rgb(*ACCENT)
        ctx.arc(W - 170, 92, 18, 0, 6.3); ctx.fill()
        ctx.move_to(W - 140, 110); ctx.show_text("REC")
    vg = cairo.RadialGradient(W / 2, H / 2, 300, W / 2, H / 2, 1200)
    vg.add_color_stop_rgba(0, 0, 0, 0, 0)
    vg.add_color_stop_rgba(1, 0, 0, 0, 0.8)
    ctx.set_source(vg); ctx.paint()


# ---------------------------------------------------------------- post-effets
_GRAIN = []


def _grains():
    if not _GRAIN:
        rnd = random.Random(3)
        for _ in range(6):
            s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W // 2, H // 2)
            data = s.get_data()
            import numpy as np
            a = np.frombuffer(data, dtype=np.uint8).reshape(H // 2, s.get_stride() // 4, 4)
            n = np.random.default_rng(rnd.randint(0, 9999)).integers(0, 255, (H // 2, W // 2), dtype=np.uint8)
            alpha = 24
            v = (n.astype(np.uint16) * alpha // 255).astype(np.uint8)
            a[:, :W // 2, 0] = v; a[:, :W // 2, 1] = v; a[:, :W // 2, 2] = v; a[:, :W // 2, 3] = alpha
            s.mark_dirty()
            _GRAIN.append(s)
    return _GRAIN


def post(ctx, t, frame, flicker=0.0):
    vg = cairo.RadialGradient(W / 2, H / 2, 420, W / 2, H / 2, 1250)
    vg.add_color_stop_rgba(0, 0, 0, 0, 0)
    vg.add_color_stop_rgba(1, 0, 0, 0, 0.85)
    ctx.set_source(vg); ctx.paint()
    # brouillard qui dérive
    for i in range(5):
        x = (i * 260 + t * (25 + i * 7)) % (W + 600) - 300
        glow(ctx, x, 1250 + i * 120 + math.sin(t + i) * 40, 420, (1, 1, 1), 0.035)
    g = _grains()[(frame // 2) % 6]   # grain à 15 i/s : plus léger à compresser
    ctx.save(); ctx.scale(2, 2); ctx.set_source_surface(g, 0, 0)
    ctx.set_operator(cairo.OPERATOR_ADD); ctx.paint(); ctx.restore()
    if flicker:
        ctx.set_source_rgba(0, 0, 0, flicker); ctx.paint()


def sous_titre(ctx, mot, cle=False, pop=1.0, y=1330):
    ctx.save()
    ctx.select_font_face("Anton", 0, 0)
    ctx.set_font_size(132)
    mot = mot.upper()
    ext = ctx.text_extents(mot)
    if ext.width > W * 0.86:   # ajuste la taille pour ne jamais déborder
        ctx.set_font_size(132 * W * 0.86 / ext.width)
        ext = ctx.text_extents(mot)
    ctx.translate(W / 2, y)
    ctx.scale(pop, pop)
    ctx.move_to(-ext.width / 2 - ext.x_bearing, ext.height / 2)
    ctx.text_path(mot)
    ctx.set_source_rgb(0, 0, 0); ctx.set_line_width(16)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.stroke_preserve()
    ctx.set_source_rgb(*(ACCENT if cle else (1, 1, 1))); ctx.fill()
    ctx.restore()


def porte_entree(ctx, t, coups=0.0, pieds=False, judas=False):
    """Porte d'entrée vue de l'intérieur, lumière du couloir sous la porte."""
    ctx.set_source_rgb(0.05, 0.05, 0.05); ctx.paint()
    g = cairo.LinearGradient(0, 0, W, 0)
    g.add_color_stop_rgb(0, .10, .10, .10); g.add_color_stop_rgb(.5, .16, .16, .16); g.add_color_stop_rgb(1, .08, .08, .08)
    ctx.set_source(g); ctx.rectangle(0, 0, W, 1560); ctx.fill()
    ctx.set_source_rgb(.09, .09, .09); ctx.rectangle(0, 1560, W, 360); ctx.fill()
    sh = math.sin(t * 70) * 7 * coups
    x0, y0, dw, dh = 250 + sh, 300, 580, 1260
    ctx.set_source_rgb(.03, .03, .03); ctx.rectangle(x0 - 40, y0 - 40, dw + 80, dh + 40); ctx.fill()
    ctx.set_source_rgb(.19, .19, .19); ctx.rectangle(x0, y0, dw, dh); ctx.fill()
    ctx.set_source_rgba(0, 0, 0, .35); ctx.set_line_width(8)
    for (a, b, c, d) in [(60, 80, 460, 460), (60, 640, 460, 520)]:
        ctx.rectangle(x0 + a, y0 + b, c, d); ctx.stroke()
    # judas
    ctx.set_source_rgb(.55, .55, .55); ctx.arc(x0 + dw / 2, y0 + 430, 16, 0, 6.3); ctx.fill()
    if judas:
        glow(ctx, x0 + dw / 2, y0 + 430, 60, (1, 1, 1), .5 + .3 * math.sin(t * 5))
    # chaîne
    ctx.set_source_rgb(.5, .5, .5); ctx.set_line_width(6)
    for i in range(9):
        cx = x0 + dw - 40 - i * 18; cy = y0 + 640 + math.sin(i * .5) * 40 + math.sin(t * 3 + i) * 3 * (1 + 4 * coups)
        ctx.arc(cx, cy, 9, 0, 6.3); ctx.stroke()
    ctx.set_source_rgb(.6, .6, .6); ctx.arc(x0 + 70, y0 + 700, 20, 0, 6.3); ctx.fill()
    # filet de lumière sous la porte
    strip = .75 + .25 * math.sin(t * 19) * math.sin(t * 3)
    ctx.set_source_rgba(1, 1, 1, .85 * strip); ctx.rectangle(x0, y0 + dh, dw, 12); ctx.fill()
    glow(ctx, x0 + dw / 2, y0 + dh + 10, 420, (1, 1, 1), .14 * strip)
    if pieds:
        ctx.set_source_rgb(0, 0, 0)
        off = math.sin(t * .8) * 10
        ctx.rectangle(x0 + 170 + off, y0 + dh, 90, 12); ctx.rectangle(x0 + 320 + off, y0 + dh, 90, 12); ctx.fill()
    for i in range(int(25 * coups)):   # poussière qui tombe à chaque coup
        r = random.Random(i)
        ctx.set_source_rgba(1, 1, 1, .3)
        ctx.arc(x0 + r.uniform(0, dw), (y0 + r.uniform(0, 400) + t * 200) % dh + y0, 2.5, 0, 6.3); ctx.fill()


def noir(ctx, t):
    ctx.set_source_rgb(0.01, 0.01, 0.01); ctx.paint()
    for i in range(6):
        x = (i * 210 + t * (60 + i * 14)) % (W + 600) - 300
        glow(ctx, x, 700 + i * 160 + math.sin(t * 1.5 + i) * 90, 480, (1, 1, 1), 0.08)
    rnd = random.Random(11)
    for i in range(90):   # cendres rouges qui montent
        px = rnd.uniform(0, W) + math.sin(t * 1.2 + i) * 40
        py = (rnd.uniform(0, H) - t * rnd.uniform(60, 160)) % H
        ctx.set_source_rgba(ACCENT[0], ACCENT[1], ACCENT[2], rnd.uniform(.25, .7))
        ctx.arc(px, py, rnd.uniform(2, 5), 0, 6.3); ctx.fill()
    glow(ctx, W / 2, 960, 300 + 40 * math.sin(t * 2), ACCENT, 0.08)


# Points de cadrage nommés (x, y) par décor
FOCUS = {
    "couloir": {"centre": (540, 900), "4B": (760, 830), "figure": (560, 1050), "fond": (540, 860)},
    "telephone": {"centre": (540, 980), "ecran": (540, 900)},
    "chambre": {"centre": (540, 960), "porte": (220, 1000), "chaise": (560, 1150), "horloge": (740, 1140),
                "lit": (400, 1550), "fenetre": (810, 620)},
    "porte_entree": {"centre": (540, 900), "bas": (540, 1500), "judas": (540, 730), "chaine": (700, 940)},
    "noir": {"centre": (540, 960)},
}
SCENES = {"couloir": couloir, "telephone": telephone, "chambre": chambre,
          "porte_entree": porte_entree, "noir": noir}
