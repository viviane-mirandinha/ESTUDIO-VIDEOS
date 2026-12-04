# pronuncia.py — dicionário de pronúncia: troca a escrita SÓ no texto que vai pra voz (roteiro e legenda ficam como estão).
# Regra: {"de": "imagine", "para": "imagíne", "quando": "sempre" | "pergunta", "vozes": "voxcpm2" | "todas"}
import json
import os
import re
import threading
import uuid
from pathlib import Path

ARQUIVO = Path(os.environ.get("ESTUDIO_PRONUNCIA") or Path(__file__).resolve().parents[2] / "pronuncia.json")
TRAVA = threading.RLock()
# testadas de ouvido pelo usuário em 30/11/2026 com a voz VoxCPM2
PADRAO = [{"id": "imagine", "de": "imagine", "para": "imagíne", "quando": "sempre", "vozes": "voxcpm2"},
          {"id": "porque", "de": "por que", "para": "por quê", "quando": "pergunta", "vozes": "voxcpm2"}]


def ler():
    with TRAVA:
        try:
            d = json.loads(ARQUIVO.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            return [dict(x) for x in PADRAO]
        except ValueError:
            raise RuntimeError(f"O dicionário de pronúncia está estragado: {ARQUIVO}")
        return d if isinstance(d, list) else []


def _gravar(lst):
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ARQUIVO.with_suffix(".tmp")
    tmp.write_text(json.dumps(lst, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ARQUIVO)


def salvar(de, para, quando="sempre", vozes="voxcpm2"):
    """Cria a regra, ou troca a que já existe para a mesma escrita e o mesmo 'quando'."""
    de, para = " ".join(str(de or "").split()), " ".join(str(para or "").split())
    if not de or not para or len(de) > 80 or len(para) > 80:
        raise ValueError("Preencha a palavra e como a voz deve ler (até 80 letras cada).")
    if not re.search(r"\w", de):
        raise ValueError("A palavra precisa ter letras ou números.")
    regra = {"id": uuid.uuid4().hex[:8], "de": de, "para": para, "quando": "pergunta" if quando == "pergunta" else "sempre",
             "vozes": "todas" if vozes == "todas" else "voxcpm2"}
    with TRAVA:
        lst = [x for x in ler() if (x.get("de", "").lower(), x.get("quando")) != (de.lower(), regra["quando"])]
        _gravar(lst + [regra])
    return regra


def apagar(rid):
    with TRAVA:
        lst = ler()
        novo = [x for x in lst if x.get("id") != rid]
        if len(novo) != len(lst):
            _gravar(novo)
        return len(novo) != len(lst)


def _trocar(trecho, de, para):
    padrao = r"(?<![\w-])" + r"\s+".join(re.escape(p) for p in de.split()) + r"(?![\w-])"

    def novo(m):   # mantém a maiúscula do começo
        return para[0].upper() + para[1:] if m.group(0)[0].isupper() else para
    return re.sub(padrao, novo, trecho, flags=re.IGNORECASE)


def aplicar(texto, voxcpm2=False, regras=None):
    """Texto que vai pra voz. `voxcpm2` diz se a voz é do VoxCPM2 (regras marcadas só pra ele)."""
    regras = [r for r in (ler() if regras is None else regras) if voxcpm2 or r.get("vozes") == "todas"]
    if not regras:
        return texto
    partes = re.split(r"((?<=[.!?…])[\"'”’)\]]*\s+|\n+)", texto)   # frase a frase, guardando os espaços
    for i in range(0, len(partes), 2):
        pergunta = bool(re.search(r"\?[\"'”’)\]\s]*$", partes[i] + (partes[i + 1] if i + 1 < len(partes) else "")))
        for r in regras:
            if r.get("quando") != "pergunta" or pergunta:
                partes[i] = _trocar(partes[i], r["de"], r["para"])
    return "".join(partes)
