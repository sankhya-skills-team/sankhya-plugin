"""Importa as evidencias registradas por fase em Markdown (docs/evidencias/).

Uso: python importar_evidencias.py <INDEX.md> [--saida arquivo.json]

Serve ao modo em que cada fase grava um registro .md e uma pasta de imagens
(Evidencias: no CLAUDE.md do projeto). Le o INDEX.md, abre os arquivos de fase
que ele cita na coluna "Arquivo" e converte as tabelas de cenarios em testes:
qualquer tabela com as colunas "esperado" e "status" ou "imagem" (as demais,
como passos, funcionalidade e obtido, sao opcionais).

O resultado e um ponto de partida, nao a palavra final: os registros de fase sao
texto livre, e o que nao tem tabela de cenarios (por exemplo uma fase sem tela)
sai em "avisos" para o autor do documento decidir. Imprime um JSON:
{"funcionalidades": [...], "pasta_imagens": "...", "avisos": [...]}.

As imagens ficam onde estao: os testes apontam o caminho relativo a
"pasta_imagens" (img/ ao lado do INDEX.md, se existir), que serve de
"pasta_evidencias" do dados.json.
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _markdown import celula, indice, ler_tabelas, limpar_md, sem_acento

PASTA_IMAGENS = "img"
EXTENSOES_IMAGEM = (".png", ".jpg", ".jpeg", ".gif", ".webp")
STATUS_APROVADO = ("ok", "passou", "aprovado", "vigente", "sucesso")
STATUS_REPROVADO = ("falhou", "reprovado", "erro", "falha")


def _ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return f.read()


def _status(texto):
    t = sem_acento(limpar_md(texto)).lower()
    if any(p in t for p in STATUS_REPROVADO):
        return "reprovado"
    if any(p in t for p in STATUS_APROVADO):
        return "aprovado"
    return "pendente"


def _imagens(texto):
    """Nomes de arquivo de imagem citados em uma celula (separados por virgula ou espaco)."""
    nomes = re.findall(r"[\w][\w .\-/]*?\.(?:png|jpe?g|gif|webp)", limpar_md(texto), re.I)
    return [n.strip() for n in nomes]


def arquivos_de_fase(indice_md, pasta):
    """Arquivos .md citados na coluna "Arquivo" do INDEX.md, sem repetir."""
    nomes = []
    for tabela in ler_tabelas(indice_md):
        i_arquivo = indice(tabela["cabecalho"], "arquivo")
        if i_arquivo is None:
            continue
        for linha in tabela["linhas"]:
            for nome in re.findall(r"[\w.\-]+\.md", celula(linha, i_arquivo)):
                caminho = os.path.join(pasta, nome)
                if caminho not in nomes:
                    nomes.append(caminho)
    return nomes


def testes_do_registro(texto, avisos, origem):
    """{funcionalidade: [teste, ...]} das tabelas de cenarios de um registro de fase."""
    por_func, achou = {}, False
    for tabela in ler_tabelas(texto):
        cab = tabela["cabecalho"]
        i_esperado = indice(cab, "esperado")
        i_status, i_imagem = indice(cab, "status"), indice(cab, "imagem")
        if i_esperado is None or (i_status is None and i_imagem is None):
            continue
        achou = True
        i_func, i_passos = indice(cab, "funcionalidade"), indice(cab, "passos", "cenario", "caso")
        for linha in tabela["linhas"]:
            esperado = limpar_md(celula(linha, i_esperado))
            nome = limpar_md(celula(linha, i_passos)) or esperado
            if not nome:
                continue
            teste = {"nome": nome, "esperado": esperado,
                     "status": _status(celula(linha, i_status)) if i_status is not None
                               else "pendente"}
            imagens = _imagens(celula(linha, i_imagem)) if i_imagem is not None else []
            if imagens:
                teste["evidencias"] = [{"arquivo": n, "legenda": nome} for n in imagens]
            func = limpar_md(celula(linha, i_func)) or "Sem funcionalidade informada"
            por_func.setdefault(func, []).append(teste)
    if not achou:
        avisos.append("%s: sem tabela de cenarios (esperado e status ou imagem); "
                      "registrar a evidencia em texto no documento." % os.path.basename(origem))
    return por_func


def importar(caminho_indice):
    pasta = os.path.dirname(os.path.abspath(caminho_indice))
    avisos, funcionalidades = [], {}
    for caminho in arquivos_de_fase(_ler(caminho_indice), pasta):
        if not os.path.isfile(caminho):
            avisos.append("%s citado no INDEX.md e nao encontrado." % os.path.basename(caminho))
            continue
        for func, testes in testes_do_registro(_ler(caminho), avisos, caminho).items():
            funcionalidades.setdefault(func, []).extend(testes)
    pasta_imagens = os.path.join(pasta, PASTA_IMAGENS)
    return {
        "funcionalidades": [{"titulo": f, "tipo": "servico", "passos": [], "testes": t}
                            for f, t in funcionalidades.items()],
        "pasta_imagens": pasta_imagens if os.path.isdir(pasta_imagens) else pasta,
        "avisos": avisos,
    }


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("indice")
    ap.add_argument("--saida")
    args = ap.parse_args(argv)
    saida = json.dumps(importar(args.indice), ensure_ascii=False, indent=2)
    if args.saida:
        with open(args.saida, "w", encoding="utf-8") as f:
            f.write(saida + "\n")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(saida)


if __name__ == "__main__":
    main(sys.argv[1:])
