# historico_ideias.py — toda ideia mostrada fica guardada em editor/ideias/historico-sugestoes.json pra não ser sugerida de novo.
# A conferência de repetição é feita aqui no PC (não gasta token).
import json
import os
import re
import threading
import unicodedata
import uuid
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

ARQUIVO = Path(os.environ.get("ESTUDIO_HIST_IDEIAS") or Path(__file__).resolve().parents[2] / "ideias" / "historico-sugestoes.json")
TRAVA = threading.RLock()
_VAZIAS = set(("a o as os um uma uns umas de do da dos das em no na nos nas por para pra pro com sem sob sobre que quem qual quando como "
               "onde porque e ou mas se ao aos seu sua seus suas ele ela eles elas voce isso esse essa este esta mais menos muito "
               "ja nao sim ser foi era sao vai tem ter so ate entre depois antes").split())


def _palavras(texto):
    t = unicodedata.normalize("NFKD", str(texto or "").lower()).encode("ascii", "ignore").decode()
    return {w[:-1] if len(w) > 4 and w.endswith("s") else w for w in re.findall(r"[a-z0-9]+", t) if w not in _VAZIAS}


def ler():
    with TRAVA:
        try:
            d = json.loads(ARQUIVO.read_text(encoding="utf-8"))
            return d if isinstance(d, list) else []
        except FileNotFoundError:
            return []
        except ValueError:   # arquivo estragado: guarda uma cópia em vez de gravar por cima
            os.replace(ARQUIVO, ARQUIVO.with_name(f"{ARQUIVO.stem}.estragado-{datetime.now():%Y%m%d-%H%M%S}.json"))
            return []


def _gravar(lst):
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ARQUIVO.with_suffix(".tmp")
    tmp.write_text(json.dumps(lst, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ARQUIVO)


def guardar(ideias, **extra):
    """Acrescenta as ideias mostradas (mais antigas primeiro)."""
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    with TRAVA:
        _gravar(ler() + [{"id": uuid.uuid4().hex[:10], "titulo": x["titulo"], "chave": x.get("chave", ""),
                          "gancho": x.get("gancho", ""), "data": agora, **extra} for x in ideias])


def apagar(iid):
    """Tira do histórico (a ideia volta a poder ser sugerida)."""
    with TRAVA:
        lst = ler()
        novo = [x for x in lst if x.get("id") != iid]
        if len(novo) != len(lst):
            _gravar(novo)
        return len(novo) != len(lst)


def para_o_pedido(contexto, limite):
    """Títulos das ideias antigas que vão no pedido: primeiro as do mesmo assunto/nicho, depois as mais recentes."""
    alvo = _palavras(contexto)
    lst = ler()

    def nota(par):
        i, x = par
        return (len(alvo & _palavras(f"{x.get('assunto', '')} {x.get('nicho', '')} {x.get('titulo', '')} {x.get('chave', '')}")), i)

    escolhidas = sorted(enumerate(lst), key=nota, reverse=True)[:limite]
    # vai o título inteiro: só o resumo-chave era curto demais e o Claude repetia a ideia com outras palavras
    return [x.get("titulo", "") for _, x in escolhidas]


def _parecidas(a, b, chave=False):
    pa, pb = _palavras(a), _palavras(b)
    if not pa or not pb:
        return False
    comum = len(pa & pb)
    if pa == pb or comum / len(pa | pb) >= 0.6:
        return True
    if chave:   # "navio teseu" dentro de "navio teseu identidade"
        return min(len(pa), len(pb)) >= 2 and comum == min(len(pa), len(pb))
    return SequenceMatcher(None, " ".join(sorted(pa)), " ".join(sorted(pb))).ratio() >= 0.85


def repetida(ideia, antigas):
    """True se a ideia é igual ou muito parecida (título ou resumo-chave) com alguma de `antigas`."""
    return any(_parecidas(ideia.get("titulo"), x.get("titulo")) or _parecidas(ideia.get("chave"), x.get("chave"), True) for x in antigas)
