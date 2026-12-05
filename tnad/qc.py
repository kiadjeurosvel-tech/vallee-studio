"""Contrôle qualité automatique. Un épisode qui échoue n'est jamais publié."""
import re
import subprocess


def _sonie(video):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", video, "-filter_complex", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else None


def _duree(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def verifier(video, rapport, apercu=False):
    checks = {}
    d = _duree(video)
    checks["duree"] = {"valeur": round(d, 1), "ok": apercu or 55 <= d <= 95, "cible": "60-90 s"}
    mv = rapport["mouvement"]
    checks["mouvement"] = {"immobile_max_s": mv["immobile_max_s"], "ok": mv["immobile_max_s"] <= 2.0,
                           "cible": "aucune image figée > 2 s"}
    checks["rythme"] = {"plan_moyen_s": rapport["plan_moyen_s"], "ok": rapport["plan_moyen_s"] <= 2.3,
                        "cible": "un plan toutes les 1,5-2 s"}
    # synchro : chaque mot est affiché pendant que sa phrase est dite, dans l'ordre
    segs = rapport["segments_voix"]; mots = rapport["mots"]
    hors = [m["mot"] for m in mots if not any(a - 0.05 <= m["debut"] and m["fin"] <= b + 0.05 for a, b in segs)]
    ordre = all(mots[i]["debut"] <= mots[i + 1]["debut"] for i in range(len(mots) - 1))
    checks["synchro"] = {"mots_hors_voix": hors[:5], "ok": not hors and ordre}
    vc = rapport.get("voix_controle", [])
    if vc:
        mauvaises = [v for v in vc if v["erreur"] > 0.2 or v["duree"] > 1.7 * v.get("attendu", 99) + 0.5]
        checks["voix_intelligible"] = {"lignes_douteuses": mauvaises, "ok": not mauvaises,
                                       "cible": "Whisper retrouve chaque phrase (écart phonétique <= 20 %, pas de répétition)"}
    lufs = _sonie(video)
    checks["sonie"] = {"lufs": lufs, "ok": lufs is not None and -17 <= lufs <= -11, "cible": "-14 LUFS"}
    return {"ok": all(c["ok"] for c in checks.values()), "checks": checks}
