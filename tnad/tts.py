"""Voix off. Moteur principal : Chatterbox Multilingual (MIT, local, gratuit).
Moteur « muet » : silence calibré, pour tester l'image sans GPU ni téléchargement."""
import numpy as np

SR = 44100


def _trim(x, sr, thr=0.012, pad=0.06):
    env = np.convolve(np.abs(x), np.ones(int(sr * 0.02)) / int(sr * 0.02), mode="same")
    idx = np.where(env > thr * max(env.max(), 1e-6) * 8)[0] if env.max() > 0 else []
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

    import torch
    _orig = torch.load

    def _load(*a, **k):
        k.setdefault("map_location", torch.device("cpu"))
        return _orig(*a, **k)

    torch.load = _load
    torch.set_num_threads(max(1, torch.get_num_threads()))
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    model = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    out = []
    for i, l in enumerate(lignes):
        texte = l.get("tts", l["texte"])
        kw = dict(language_id="fr", exaggeration=float(l.get("emotion", 0.5)),
                  cfg_weight=0.35, temperature=0.75)
        if reference:
            kw["audio_prompt_path"] = reference
        torch.manual_seed(1000 + i)
        wav = model.generate(texte, **kw)
        x = wav.squeeze().detach().cpu().numpy().astype(np.float32)
        x = _trim(x, model.sr)
        out.append(_resample(x, model.sr))
        print(f"  voix {i + 1}/{len(lignes)} : {len(x) / model.sr:.1f} s", flush=True)
    return out
