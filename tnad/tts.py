"""Voix off. Moteur principal : Chatterbox Multilingual (MIT, local, gratuit).
Moteur « muet » : silence calibré, pour tester l'image sans GPU ni téléchargement."""
import numpy as np

SR = 44100


def _trim(x, sr, pad=0.08):
    """Coupe le silence au début/fin (seuil absolu -45 dB : ne mange pas les chuchotements)."""
    env = np.convolve(np.abs(x), np.ones(int(sr * 0.02)) / int(sr * 0.02), mode="same")
    idx = np.where(env > 10 ** (-45 / 20))[0]
    if len(idx) == 0:
        return x
    a = max(0, idx[0] - int(pad * sr))
    b = min(len(x), idx[-1] + int(pad * sr))
    return x[a:b]


def _resample(x, sr_in, sr_out=SR):
    if sr_in == sr_out:
        return x
    n = int(len(x) * sr_out / sr_in)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def synthese(lignes, moteur="chatterbox", reference=None):
    """Renvoie une liste de tableaux float32 (44,1 kHz), un par ligne."""
    if moteur == "muet":
        out = []
        for l in lignes:
            mots = len(l["texte"].split())
            out.append(np.zeros(int(SR * (0.42 * mots + 0.25)), dtype=np.float32))
        return out

    import re
    import difflib
    import torch
    _orig = torch.load

    def _load(*a, **k):
        k.setdefault("map_location", torch.device("cpu"))
        return _orig(*a, **k)

    torch.load = _load
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    from faster_whisper import WhisperModel
    model = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    asr = WhisperModel("small", device="cpu", compute_type="int8")

    def mots(t):
        t = t.lower().replace("’", "'")
        t = re.sub(r"(\d+)\s*h\s*(\d+)", r"\1h\2", t)
        t = t.replace("4b", "quatre b").replace("4 b", "quatre b")
        return re.findall(r"[a-zàâçéèêëîïôûùüÿœ0-9]+", t)

    def son(t):
        """Approximation phonétique : on compare les sons, pas l'orthographe
        (« tu rembobines » = « tu rends bobine », « d'où elle sort » = « d'Ouelsor »)."""
        t = "".join(mots(t))
        for a, b in [("eau", "o"), ("au", "o"), ("ai", "e"), ("ei", "e"), ("en", "an"), ("em", "an"),
                     ("am", "an"), ("om", "on"), ("ph", "f"), ("qu", "k"), ("c", "k"), ("é", "e"), ("è", "e"),
                     ("ê", "e"), ("à", "a"), ("â", "a"), ("ù", "u"), ("û", "u"), ("ô", "o"), ("î", "i"),
                     ("ï", "i"), ("ç", "s"), ("h", ""), ("x", "s"), ("z", "s"), ("y", "i"), ("w", "v")]:
            t = t.replace(a, b)
        t = re.sub(r"(.)\1+", r"\1", t)
        return re.sub(r"[est](?=$)", "", t)

    def erreur(attendu, entendu):
        a, b = son(attendu), son(entendu)
        return 1 - difflib.SequenceMatcher(a=a, b=b).ratio()

    out = []
    rapport = []
    for i, l in enumerate(lignes):
        texte = l.get("tts", l["texte"])
        attendu_s = 0.36 * len(mots(texte)) + 0.4
        meilleur = None
        for essai in range(3):
            kw = dict(language_id="fr", exaggeration=min(0.6, 0.3 + 0.4 * float(l.get("emotion", 0.5))),
                      cfg_weight=0.5, temperature=0.7 if essai < 3 else 0.6)
            if reference:
                kw["audio_prompt_path"] = reference
            torch.manual_seed(1000 + i * 17 + essai * 101)
            wav = model.generate(texte, **kw)
            x = _trim(wav.squeeze().detach().cpu().numpy().astype(np.float32), model.sr)
            if len(x) > model.sr * 0.3:   # débit 8 % plus lent, sans changer la hauteur
                import librosa
                x = librosa.effects.time_stretch(x, rate=0.92).astype(np.float32)
            dur = len(x) / model.sr
            x16 = _resample(x, model.sr, 16000)
            segs, _ = asr.transcribe(x16, language="fr", beam_size=1, vad_filter=False)
            entendu = " ".join(s.text for s in segs)
            err = min(erreur(texte, entendu), erreur(l["texte"], entendu))
            ratio = dur / attendu_s
            score = err + max(0, ratio - 1.6) + max(0, 0.6 - ratio)
            print(f"  voix {i + 1}/{len(lignes)} essai {essai + 1} : {dur:.1f} s (attendu ~{attendu_s:.1f}), "
                  f"erreur {err:.2f} | « {entendu.strip()} »", flush=True)
            if meilleur is None or score < meilleur[0]:
                meilleur = (score, x, err, dur, entendu.strip())
            if err <= 0.12 and 0.6 <= ratio <= 1.6:
                break
        out.append(_resample(meilleur[1], model.sr))
        rapport.append({"ligne": i, "erreur": round(meilleur[2], 2), "duree": round(meilleur[3], 2),
                        "attendu": round(attendu_s, 2),
                        "entendu": meilleur[4]})
    synthese.rapport = rapport
    return out
