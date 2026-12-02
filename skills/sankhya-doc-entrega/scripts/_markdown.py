"""Leitura de tabelas Markdown, para os importadores (passos manuais, pontos de
atencao, evidencias). Sem dependencias externas.
"""

import re
import unicodedata

from _comum import normalizar_travessao

_CELULA = re.compile(r"(?<!\\)\|")
_SEPARADOR = re.compile(r"^\s*:?-{2,}:?\s*$")


def sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto)
                   if unicodedata.category(c) != "Mn")


def normalizar_cabecalho(texto):
    """'Fase vigente' -> 'fase vigente'; sem acento, minusculo, sem markdown."""
    return sem_acento(limpar_md(texto)).lower().strip()


def limpar_md(texto):
    """Tira crases e negrito/italico, junta espacos e troca travessao por virgula."""
    texto = re.sub(r"\*\*(.+?)\*\*", r"\1", str(texto)).replace("`", "")
    texto = re.sub(r"\s+", " ", texto).strip()
    return normalizar_travessao(texto)


def _celulas(linha):
    partes = _CELULA.split(linha.strip())
    if partes and not partes[0].strip():
        partes = partes[1:]
    if partes and not partes[-1].strip():
        partes = partes[:-1]
    return [p.strip().replace("\\|", "|") for p in partes]


def ler_tabelas(texto):
    """Lista de {"cabecalho": [...], "linhas": [[...]]}, na ordem do arquivo.

    O cabecalho sai normalizado (ver normalizar_cabecalho); as celulas das linhas
    saem como estao no arquivo, para o importador decidir o que limpar.
    """
    tabelas, linhas = [], texto.splitlines()
    i = 0
    while i < len(linhas) - 1:
        if linhas[i].lstrip().startswith("|") and all(
                _SEPARADOR.match(c) for c in _celulas(linhas[i + 1]) if c != "") \
                and linhas[i + 1].lstrip().startswith("|") and _celulas(linhas[i + 1]):
            cabecalho = [normalizar_cabecalho(c) for c in _celulas(linhas[i])]
            corpo, j = [], i + 2
            while j < len(linhas) and linhas[j].lstrip().startswith("|"):
                corpo.append(_celulas(linhas[j]))
                j += 1
            tabelas.append({"cabecalho": cabecalho, "linhas": corpo})
            i = j
        else:
            i += 1
    return tabelas


def indice(cabecalho, *nomes):
    """Posicao da primeira coluna cujo cabecalho comeca por um dos nomes, ou None."""
    for n, col in enumerate(cabecalho):
        if any(col == nome or col.startswith(nome) for nome in nomes):
            return n
    return None


def celula(linha, posicao):
    return linha[posicao] if posicao is not None and posicao < len(linha) else ""
