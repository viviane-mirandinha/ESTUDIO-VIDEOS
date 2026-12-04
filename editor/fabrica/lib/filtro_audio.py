"""filtro_audio.py — OUVE a música antes de ela entrar num vídeo: só passa instrumental, sem voz e sem ruído.

Modelo: MIT/ast-finetuned-audioset-10-10-0.4593 (BSD-3, roda no PC, na CPU). Ele dá uma nota de 0 a 1 para sons como
"fala", "canto", "coral", "música", "chiado". A faixa é ouvida INTEIRA, em trechos de ~10 s (a voz pode só aparecer
no meio). Reprovou um critério → a faixa não é usada.

Uso manual:  python editor/fabrica/lib/filtro_audio.py arquivo.mp3 [outro.mp3 ...]
"""
import subprocess
import sys
import threading

import numpy as np

MODELO = "MIT/ast-finetuned-audioset-10-10-0.4593"
SR = 16000
JANELA = int(10.24 * SR)
LOTE = 4

# nomes das classes do AudioSet
VOZ = ["Speech", "Male speech, man speaking", "Female speech, woman speaking", "Child speech, kid speaking",
       "Conversation", "Narration, monologue", "Speech synthesizer", "Singing", "Choir", "Chant", "Male singing",
       "Female singing", "Child singing", "Synthetic singing", "Rapping", "Yodeling", "Vocal music", "A capella", "Opera"]
RUIDO = ["Noise", "Environmental noise", "Static", "White noise", "Pink noise", "Hiss", "Buzz", "Hum", "Mains hum",
         "Distortion", "Cacophony", "Wind noise (microphone)", "Traffic noise, roadway noise"]

# limites (calibrados com piano/orquestra instrumental × narração × ruído)
VOZ_FORTE = 0.20     # um único trecho com voz/canto acima disso reprova
VOZ_FRACA = 0.08     # ... ou DOIS trechos acima disso
RUIDO_MAX = 0.20     # nota de ruído que, num trecho, conta como "trecho com ruído"
MUSICA_MIN = 0.30    # nota mínima de "música" para o trecho contar como música
PARTE_RUIM = 0.15    # no máximo 15% dos trechos podem não parecer música / ter ruído

_modelo = None
_trava = threading.Lock()


def _carregar():
    global _modelo
    if _modelo is None:
        from transformers import ASTForAudioClassification, AutoFeatureExtractor
        try:                                                  # já baixado: funciona sem internet
            fe = AutoFeatureExtractor.from_pretrained(MODELO, local_files_only=True)
            m = ASTForAudioClassification.from_pretrained(MODELO, local_files_only=True)
        except Exception:
            fe = AutoFeatureExtractor.from_pretrained(MODELO)
            m = ASTForAudioClassification.from_pretrained(MODELO)
        nomes = {v: i for i, v in m.config.id2label.items()}
        _modelo = (fe, m.eval(), [nomes[n] for n in VOZ if n in nomes], [nomes[n] for n in RUIDO if n in nomes], nomes["Music"])
    return _modelo


def _ler(caminho):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(caminho), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True, timeout=600)
    if r.returncode:
        raise RuntimeError("ffmpeg não conseguiu ler o áudio")
    return np.frombuffer(r.stdout, dtype=np.float32)


def analisar(caminho):
    """Devolve (aprovada, motivo). Levanta erro se o filtro não puder rodar (quem chama NÃO deve usar a faixa)."""
    import torch
    x = _ler(caminho)
    if len(x) < 30 * SR:
        return False, "curta demais"
    inicios = list(range(0, len(x) - JANELA + 1, JANELA))
    if len(x) - (inicios[-1] + JANELA) > 3 * SR:   # o final também é ouvido
        inicios.append(len(x) - JANELA)
    trechos = []   # (segundo, áudio) — silêncio não é julgado
    for i in inicios:
        w = x[i:i + JANELA]
        rms = float(np.sqrt(np.mean(w ** 2)))
        if rms > 0.002:   # ~ -54 dBFS
            # o volume é igualado antes de ouvir: gravação baixa não engana o modelo
            trechos.append((i // SR, np.clip(w * (0.08 / rms), -1, 1)))
    if len(trechos) < 3:
        return False, "quase só silêncio"
    limite_ruins = max(1, int(len(trechos) * PARTE_RUIM))
    fracos, ruins = [], []
    with _trava:
        fe, m, i_voz, i_ruido, i_musica = _carregar()
        for a in range(0, len(trechos), LOTE):
            parte = trechos[a:a + LOTE]
            ent = fe([w for _, w in parte], sampling_rate=SR, return_tensors="pt")
            with torch.no_grad():
                notas = torch.sigmoid(m(**ent).logits).numpy()
            for (seg, _), n in zip(parte, notas):
                j = max(i_voz, key=lambda k: n[k])
                nome = m.config.id2label[j]
                if n[j] >= VOZ_FORTE:
                    return False, f"tem voz/canto aos {seg}s ({nome} {n[j]:.2f})"
                if n[j] >= VOZ_FRACA:
                    fracos.append(seg)
                    if len(fracos) >= 2:
                        return False, f"parece ter voz/canto aos {fracos[0]}s e {fracos[1]}s"
                ruido = max(n[k] for k in i_ruido)
                if n[i_musica] < MUSICA_MIN or ruido >= RUIDO_MAX:
                    ruins.append((seg, float(n[i_musica]), float(ruido)))
                    if len(ruins) > limite_ruins:
                        s, mu, ru = ruins[0]
                        return False, f"ruído ou não parece música ({len(ruins)}+ trechos; ex.: {s}s música {mu:.2f}, ruído {ru:.2f})"
    return True, f"instrumental ({len(trechos)} trechos ouvidos)"


if __name__ == "__main__":
    for arq in sys.argv[1:]:
        ok, motivo = analisar(arq)
        print("APROVADA " if ok else "REPROVADA", arq, "—", motivo, flush=True)
