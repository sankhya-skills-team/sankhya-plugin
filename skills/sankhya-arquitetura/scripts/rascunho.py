"""Rascunho do processo.json a partir de uma tela ou cadastro: passos, raias, ligações e âncoras já preenchidos.

Uso: python rascunho.py <mapa.json> <tela:Nome | cadastro:ID> [saida.json]

Para cada chamada que a tela faz a um serviço (método a método) sai um passo do usuário, um do sistema com o
serviço e, se o método grava ou lê tabelas, um de resultado. O texto fica como "A escrever": quem escreve é
o Claude, lendo o código e conferindo com a pessoa. O gerador avisa enquanto sobrar rascunho.
"""

import json
import sys

from gerar_html import Indice, PREFIXO_DE_RASCUNHO, rastrear

LIMITE_TABELAS_POR_PASSO = 6


def _chamadas_da_tela(mapa, tela):
    """[(id do serviço, método)] na ordem em que a tela os cita."""
    vistas, saida = set(), []
    for a in mapa["arestas"]:
        if a["de"] == tela and a["tipo"] == "chama":
            chave = (a["para"], a.get("detalhe", ""))
            if chave not in vistas:
                vistas.add(chave)
                saida.append(chave)
    return saida


def _tabelas_do_metodo(indice, servico, metodo):
    classe = indice.nos[servico].get("classe")
    tocadas, _, _ = rastrear(indice, [(classe, metodo or None)])
    proprias = [t for t in sorted(tocadas) if indice.nos[t].get("tipo") != "externa"]
    return proprias[:LIMITE_TABELAS_POR_PASSO]


def montar_rascunho(mapa, entrada):
    indice = Indice(mapa)
    if entrada not in indice.nos:
        sys.exit("%s não existe no mapa" % entrada)
    nome = indice.nos[entrada].get("descricao") or indice.nos[entrada].get("nome") or entrada
    nos, ligacoes, coluna, anterior = [], [], 0, None

    def passo(raia, titulo, ancoras):
        nonlocal coluna, anterior
        id_ = "p%d" % (len(nos) + 1)
        nos.append({"id": id_, "raia": raia, "coluna": coluna, "titulo": titulo, "detalhe": "",
                    "descricao": "%s: o que a pessoa faz ou o que o sistema garante neste passo." % PREFIXO_DE_RASCUNHO,
                    "ancoras": ancoras})
        if anterior:
            ligacoes.append({"de": anterior, "para": id_})
        anterior, coluna = id_, coluna + 1

    chamadas = _chamadas_da_tela(mapa, entrada)
    if indice.nos[entrada]["id"].startswith("cadastro:"):
        instancia = [a["para"] for a in mapa["arestas"] if a["de"] == entrada and a["tipo"] == "mostra"]
        passo("usuario", "Abre o cadastro", [entrada])
        passo("dados", "Grava o registro", instancia)
    for acao in [a["para"] for a in mapa["arestas"] if a["de"] == entrada and a["tipo"] == "aciona"]:   # Módulo Java: botões do cadastro
        botao = indice.nos[acao]
        rotulo = botao.get("descricao") or botao["nome"]
        passo("usuario", "Aciona %s" % rotulo, [entrada])
        passo("sistema", "Executa %s" % rotulo, ["botao:" + botao["nome"]])
        tocadas, _, _ = rastrear(indice, [(acao, None)])
        proprias = [t for t in sorted(tocadas) if indice.nos[t].get("tipo") not in ("externa", None)][:LIMITE_TABELAS_POR_PASSO]
        if proprias:
            passo("dados", "Registra o resultado de %s" % rotulo, proprias)
    for servico, metodo in chamadas:
        passo("usuario", "Aciona %s" % metodo, [entrada])
        passo("sistema", "Executa %s" % metodo, ["%s#%s" % (servico, metodo)] if metodo else [servico])
        tabelas = _tabelas_do_metodo(indice, servico, metodo)
        if tabelas:
            passo("dados", "Registra o resultado de %s" % metodo, tabelas)
    return {"titulo": nome, "descricao": "%s: do que entra ao que sai." % PREFIXO_DE_RASCUNHO,
            "revisadoPor": "rascunho gerado, ainda sem revisão", "nos": nos, "ligacoes": ligacoes}


def main(argv):
    if len(argv) < 2:
        sys.exit("uso: python rascunho.py <mapa.json> <tela:Nome|cadastro:ID> [saida.json]")
    with open(argv[0], encoding="utf-8") as f:
        rascunho = montar_rascunho(json.load(f), argv[1])
    texto = json.dumps(rascunho, ensure_ascii=False, indent=2)
    if len(argv) > 2:
        with open(argv[2], "w", encoding="utf-8") as f:
            f.write(texto)
        print(argv[2])
    else:
        print(texto)


if __name__ == "__main__":
    main(sys.argv[1:])
