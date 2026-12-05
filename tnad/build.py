"""Construit un épisode complet : voix → timeline → son → image → montage → QC.
Usage : python -m tnad.build EPISODE.json --out out [--voix chatterbox|muet] [--reference voix.wav]"""
import argparse
import math
import json
import os
import re
import subprocess
import sys
import soundfile as sf
from . import tts, audio, render, qc

PAUSE = 0.35
FIN_DUREE = 2.6


def _mots(texte, a, b, cles):
    mots = texte.split()
    poids = [len(m) + 2 for m in mots]
    tot = sum(poids); t = a; out = []
    norm = lambda s: re.sub(r"[^\w]", "", s.lower())
    cl = {norm(c) for c in cles}
    for m, p in zip(mots, poids):
        dt = (b - a) * p / tot
        out.append({"mot": m, "debut": round(t, 3), "fin": round(t + dt, 3), "cle": norm(m) in cl})
        t += dt
    return out


def construire(ep, out_dir, voix="chatterbox", reference=None, apercu=None):
    os.makedirs(out_dir, exist_ok=True)
    lignes = list(ep["lignes"])
    lignes.append({"texte": ep.get("fin", "Tu l'avais vu venir ?"), "cles": [], "emotion": 0.5, "pause": 0.2,
                   "fin": True, "plans": [{"scene": "noir", "cadre": "large", "cam": "push"}]})
    print("1/5 voix…", flush=True)
    voix_l = tts.synthese(lignes, voix, reference)
    # timeline
    t = 0.25; segments = []; mots = []; plans = []; sfx = []; coups_t = []; t_twist = None
    for i, (l, x) in enumerate(zip(lignes, voix_l)):
        dur = len(x) / tts.SR
        a, b = t, t + dur
        segments.append((a, b))
        if l.get("twist"):
            t_twist = a
        for nom in l.get("sfx", []):
            st = max(0.0, a - (0.15 if nom != "boom" else 0.05))
            sfx.append((st, nom))
            if nom == "coups3":
                coups_t += [st + o for o in (0.0, 0.42, 0.84)]
        if not l.get("fin"):
            mots += _mots(l["texte"], a, b, l.get("cles", []))
        else:
            fin_voix = (a, b)
        t = b + l.get("pause", PAUSE)
        if i == 0:
            debut_ligne = 0.0
        else:
            debut_ligne = segments[i][0] - 0.1
        fin_ligne = t - 0.1 if i < len(lignes) - 1 else t + FIN_DUREE
        span = fin_ligne - debut_ligne
        n = max(1, math.ceil(span / 1.95))
        variantes = l["plans"]
        for j in range(n):
            base = dict(variantes[j % len(variantes)])
            if j >= len(variantes):   # plus de plans que prévus : on varie cadre et mouvement
                base["cadre"] = ["moyen", "serre", "large"][j % 3]
                base["cam"] = render.CAMS[(j + i) % len(render.CAMS)]
            base["debut"] = round(debut_ligne + span * j / n, 3)
            base["fin"] = round(debut_ligne + span * (j + 1) / n, 3)
            plans.append(base)
    duree = t + FIN_DUREE
    plans[-1]["fin"] = duree
    for k in range(1, len(plans)):
        plans[k]["debut"] = plans[k - 1]["fin"]
    mots_fin = _mots(lignes[-1]["texte"], *fin_voix, [])
    for m in mots_fin:
        m["cle"] = True
    mots += mots_fin
    cuts = [p["debut"] for p in plans[1:]]

    print(f"2/5 son… ({duree:.1f} s, {len(plans)} plans)", flush=True)
    st = audio.mix(voix_l, segments, duree, cuts, sfx, t_twist)
    wav = os.path.join(out_dir, "son.wav"); sf.write(wav, st, audio.SR)

    print("3/5 image…", flush=True)
    vid = os.path.join(out_dir, "image.mp4")
    r = render.Rendu(plans, mots, duree, coups_t, t_twist, lignes[-1]["texte"], fin_voix[1] + 0.05)
    mvt = r.run(vid, apercu)

    print("4/5 montage…", flush=True)
    final = os.path.join(out_dir, f"{ep['id']}.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-i", wav, "-c:v", "copy",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "192k",
                    "-shortest", "-movflags", "+faststart", final], check=True)
    if t_twist:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t_twist + 0.9:.2f}", "-i", final,
                        "-frames:v", "1", os.path.join(out_dir, f"{ep['id']}_miniature.jpg")], check=False)
    with open(os.path.join(out_dir, f"{ep['id']}_legende.txt"), "w") as f:
        f.write(ep.get("legende", ep.get("titre", "")))

    print("5/5 contrôle qualité…", flush=True)
    rapport = {"id": ep["id"], "titre": ep.get("titre"), "duree": round(duree, 2), "plans": len(plans),
               "plan_moyen_s": round(duree / len(plans), 2), "segments_voix": segments, "mots": mots,
               "mouvement": mvt, "voix": voix,
               "voix_controle": getattr(tts.synthese, "rapport", [])}
    rapport["qc"] = qc.verifier(final, rapport, apercu=bool(apercu))
    with open(os.path.join(out_dir, f"{ep['id']}_rapport.json"), "w") as f:
        json.dump(rapport, f, ensure_ascii=False, indent=1)
    os.remove(vid)
    return final, rapport


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode"); ap.add_argument("--out", default="out")
    ap.add_argument("--voix", default="chatterbox"); ap.add_argument("--reference", default=None)
    ap.add_argument("--apercu", type=float, default=None, help="ne rendre que N secondes")
    a = ap.parse_args()
    ep = json.load(open(a.episode, encoding="utf-8"))
    final, rapport = construire(ep, a.out, a.voix, a.reference, a.apercu)
    q = rapport["qc"]
    print(json.dumps(q, ensure_ascii=False, indent=1))
    print("VIDÉO :", final)
    sys.exit(0 if q["ok"] else 2)


if __name__ == "__main__":
    main()
