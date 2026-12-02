"""Importa passos manuais de deploy e pontos de atencao do projeto, em Markdown.

Uso: python importar_passos.py <passos.md> [--pontos <pontos.md>] [--saida arquivo.json]

Passos manuais: a tabela com a coluna "Passo" vira itens do checklist de deploy
com tipo "passo_manual". Colunas reconhecidas: Passo, Onde, Detalhe, Origem e,
se houver, Quando ("antes" ou "pre" vai para pre_requisitos; o resto, para
pos_deploy).

Pontos de atencao (--pontos): as linhas das tabelas com as colunas "Ponto" e
"Destino" cujo destino cita a entrega saem em "pontos_entrega". Eles ficam
como estao (texto limpo); quem monta o documento resume em linguagem funcional,
porque muitos pontos sao tecnicos demais para o cliente.

O texto sai sem markdown e sem travessao (o lint da Etapa 6.5 barra travessao).
Imprime um JSON: {"pre_requisitos": [...], "pos_deploy": [...], "pontos_entrega": [...]}.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _markdown import celula, indice, ler_tabelas, limpar_md, sem_acento


def _ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return f.read()


def importar_passos(texto):
    pre, pos = [], []
    for tabela in ler_tabelas(texto):
        cab = tabela["cabecalho"]
        i_passo = indice(cab, "passo")
        if i_passo is None:
            continue
        i_onde, i_detalhe = indice(cab, "onde"), indice(cab, "detalhe")
        i_origem, i_quando = indice(cab, "origem"), indice(cab, "quando", "momento")
        for linha in tabela["linhas"]:
            nome = limpar_md(celula(linha, i_passo))
            if not nome:
                continue
            item = {"tipo": "passo_manual", "nome": nome}
            for chave, posicao in (("onde", i_onde), ("descricao", i_detalhe)):
                valor = limpar_md(celula(linha, posicao))
                if valor:
                    item[chave] = valor
            origem = limpar_md(celula(linha, i_origem))
            if origem:
                item["observacao"] = "Origem: " + origem
            antes = sem_acento(limpar_md(celula(linha, i_quando))).lower()
            (pre if antes.startswith(("antes", "pre")) else pos).append(item)
    return pre, pos


def importar_pontos(texto):
    pontos = []
    for tabela in ler_tabelas(texto):
        cab = tabela["cabecalho"]
        i_ponto, i_destino = indice(cab, "ponto"), indice(cab, "destino")
        if i_ponto is None or i_destino is None:
            continue
        i_origem = indice(cab, "origem")
        for linha in tabela["linhas"]:
            destino = sem_acento(limpar_md(celula(linha, i_destino))).lower()
            if "entrega" not in destino:
                continue
            pontos.append({"numero": limpar_md(celula(linha, 0)),
                           "texto": limpar_md(celula(linha, i_ponto)),
                           "origem": limpar_md(celula(linha, i_origem))})
    return pontos


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("passos")
    ap.add_argument("--pontos")
    ap.add_argument("--saida")
    args = ap.parse_args(argv)

    pre, pos = importar_passos(_ler(args.passos))
    resultado = {"pre_requisitos": pre, "pos_deploy": pos,
                 "pontos_entrega": importar_pontos(_ler(args.pontos)) if args.pontos else []}
    saida = json.dumps(resultado, ensure_ascii=False, indent=2)
    if args.saida:
        with open(args.saida, "w", encoding="utf-8") as f:
            f.write(saida + "\n")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(saida)


if __name__ == "__main__":
    main(sys.argv[1:])
