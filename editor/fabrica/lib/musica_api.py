"""musica_api.py — busca música de fundo ONLINE, SEM obrigação de crédito.

Fonte: Wikimedia Commons (pelo Openverse), só CC0 1.0 (uso comercial, sem crédito).
A coleção "netlabels" do Internet Archive foi REMOVIDA: trazia ruído, faixas cantadas (inclusive em russo) e falas.
Título e etiquetas só fazem a primeira triagem; quem decide é o filtro_audio.py, que ouve a faixa (ver musica.py).
Sem chave de API.
"""
import json
import random
import re
import time
import urllib.parse
import urllib.request
from datetime import date

UA = {"User-Agent": "EstudioVideos-local/1.0 (musica de fundo CC0)"}
RUIM = re.compile(r"podcast|audiobook|audio book|audiolivro|speech|sermon|lecture|interview|radio show|talk|spoken|news|"
                  r"episode|episodio|ep\.|chapter|capitulo|voice|vocal samples|asmr|sound effect|sfx|field recording", re.I)
MIN_S, MAX_S, MAX_MB = 60, 900, 30
# se o clima pedido não tiver faixas boas, tenta o parecido
VIZINHO = {"epico": ["suspense", "triste"], "triste": ["calmo"], "leve": ["calmo", "tecnologia"], "terror": ["suspense", "triste"],
           "acao": ["tecnologia", "epico"], "tecnologia": ["calmo"], "suspense": ["calmo"], "calmo": ["suspense"]}


def _get_json(url, tentativas=3):
    ult = None
    for i in range(tentativas):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                d = json.load(r)
            if isinstance(d, dict) and d.get("error"):   # o backend do archive.org falha de vez em quando
                raise RuntimeError(d["error"])
            return d
        except Exception as e:
            ult = e
            time.sleep(1.2 * (i + 1))
    raise ult


def _texto(s):
    """Conserta títulos com acento quebrado (UTF-8 lido como latin-1), que o archive.org tem às vezes."""
    s = str(s)
    try:
        return s.encode("latin-1").decode("utf-8")
    except Exception:
        return s


# ── Fonte: Wikimedia Commons (via Openverse). Gravações CC0, principalmente clássicas e instrumentais. ──────────
OPENVERSE = "https://api.openverse.org/v1/audio/"
WIKI_RUIM = re.compile(r"recitation|murattal|quran|koran|surah|chapter|anthem|himno|hymne|himne|hino |national|"
                       r"pronunciation|spoken|reading|lecture|speech|interview|prayer|chant|sermon|mass for", re.I)
WIKI_TERMOS = {   # clima -> buscas (o Openverse devolve no máximo 240 por busca, então variamos)
    "epico": ["symphony", "orchestra", "overture", "march", "fanfare", "brass"],
    "triste": ["piano", "sonata", "nocturne", "elegy", "violin", "requiem"],
    "calmo": ["piano", "nocturne", "lullaby", "violin", "prelude"],
    "suspense": ["toccata", "requiem", "fugue", "dark"],
    "tecnologia": ["8-bit", "chiptune", "synth"],
    "acao": ["chiptune", "8-bit", "game", "rock"],
    "leve": ["chiptune", "8-bit", "waltz", "polka"],
}


def _openverse(termo, pagina=1):
    p = {"source": "wikimedia_audio", "license": "cc0", "page_size": 20, "page": pagina, "q": termo, "mature": "false"}
    return _get_json(OPENVERSE + "?" + urllib.parse.urlencode(p))


def _buscar_wiki(clima, ja_usadas):
    termos = WIKI_TERMOS.get(clima)
    if not termos:
        return None
    termo = random.choice(termos)
    try:
        d = _openverse(termo)
        paginas = int(d.get("page_count") or 1)
        if paginas > 1:
            d = _openverse(termo, random.randint(1, min(paginas, 12)))
    except Exception:
        return None
    itens = d.get("results", [])
    random.shuffle(itens)
    for x in itens:
        dur, mb = (x.get("duration") or 0) / 1000, (x.get("filesize") and int(x["filesize"]) or 0) / 1e6
        texto = " ".join(str(x.get(k) or "") for k in ("title", "creator")) + " " + " ".join(
            (t.get("name", "") if isinstance(t, dict) else str(t)) for t in (x.get("tags") or []))
        if x.get("license") != "cc0" or not x.get("url") or f"wm/{x['id']}" in ja_usadas:
            continue
        if not (MIN_S <= dur <= MAX_S) or (mb and mb > MAX_MB):
            continue
        if WIKI_RUIM.search(texto) or RUIM.search(texto):
            continue
        return {"identificador": "wm", "arquivo_remoto": x["id"], "duracao": round(dur), "fonte": "Wikimedia Commons",
                "titulo": _texto(x.get("title") or "sem título")[:120], "autor": _texto(x.get("creator") or "autor desconhecido")[:120],
                "licenca_url": x.get("license_url") or "https://creativecommons.org/publicdomain/zero/1.0/",
                "pagina": x.get("foreign_landing_url") or "", "url": x["url"], "clima": clima}
    return None


def buscar(climas, ja_usadas=()):
    """Procura uma faixa CC0 para os climas (do melhor para o pior). Devolve dict ou None."""
    ordem = []
    for c in climas:   # climas pedidos + vizinhos, sem repetir
        for x in [c] + VIZINHO.get(c, []):
            if x not in ordem:
                ordem.append(x)
    for clima in ordem:
        f = _buscar_wiki(clima, ja_usadas)
        if f:
            return f
    return None


def comprovante(f):
    """Texto do comprovante de licença gravado na pasta do vídeo (prova em caso de reivindicação)."""
    return (f"Música de fundo — comprovante de licença (gerado em {date.today().isoformat()})\n\n"
            f"Faixa: {f['titulo']}\nAutor: {f['autor']}\nFonte: {f.get('fonte', 'Internet Archive')}\nPágina: {f['pagina']}\nArquivo: {f['arquivo_remoto']}\n"
            f"Licença: CC0 1.0 (domínio público) — {f['licenca_url']}\n"
            "Crédito: NÃO é obrigatório. Uso comercial permitido.\n"
            "Guarde este arquivo: se o YouTube/Instagram reivindicar a música, ele mostra a licença registrada na fonte.\n")
