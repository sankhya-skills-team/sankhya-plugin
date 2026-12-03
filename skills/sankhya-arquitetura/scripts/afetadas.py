"""Quais arquivos de uma lista pertencem a uma rotina: serve para avisar que o processo.json dela pode estar defasado.

Uso: python afetadas.py <mapa.json> <processo.json> <arquivo> [<arquivo> ...]

A lista vem de quem chama (por exemplo, os arquivos da branch da fase) e a rotina é a do processo.json. O que conta é o
escopo da rotina: classes, telas, scripts de banco e arquivos de tabela que ela alcança. Mudança em arquivo de outra rotina
ou de outro pacote não aparece. Imprime uma linha JSON: {"rotina", "pacote", "arquivos"}.
"""

import json
import os
import sys

from gerar_html import resolver_processo


def _normalizar(caminho):
    return caminho.replace("\\", "/").lstrip("./").lower()


def arquivos_do_escopo(mapa, escopo):
    """Caminhos (normalizados) dos arquivos dos nós do escopo e, para tabela, o nome do arquivo de dicionário."""
    caminhos, nomes_de_tabela = set(), set()
    for no in mapa["nos"]:
        if no["id"] not in escopo:
            continue
        if no.get("arquivo"):
            caminhos.add(_normalizar(no["arquivo"]))
        caminhos.update(_normalizar(a) for a in no.get("arquivos", []))
        caminhos.update(_normalizar(s["arquivo"]) for s in no.get("scripts", []))
        if no["id"].startswith("tabela:") and no.get("tipo") != "externa":
            nomes_de_tabela.add(no["nome"].lower())
    return caminhos, nomes_de_tabela


def afetadas(mapa, processo, arquivos):
    resolvido = resolver_processo(mapa, processo, tolerante=True)
    caminhos, tabelas = arquivos_do_escopo(mapa, set(resolvido["escopo"]))
    tocados = []
    for arquivo in arquivos:
        norma = _normalizar(arquivo)
        dentro_de_pasta_de_tela = any(norma.startswith(c.rstrip("/") + "/") for c in caminhos)
        eh_dicionario = norma.startswith("datadictionary/") and os.path.splitext(os.path.basename(norma))[0] in tabelas
        if norma in caminhos or dentro_de_pasta_de_tela or eh_dicionario:
            tocados.append(arquivo)
    return {"rotina": resolvido["titulo"], "pacote": resolvido["grupo"], "arquivos": tocados}


def main(argv):
    if len(argv) < 3:
        sys.exit("uso: python afetadas.py <mapa.json> <processo.json> <arquivo> [<arquivo> ...]")
    with open(argv[0], encoding="utf-8") as f:
        mapa = json.load(f)
    with open(argv[1], encoding="utf-8") as f:
        processo = json.load(f)
    print(json.dumps(afetadas(mapa, processo, argv[2:]), ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
