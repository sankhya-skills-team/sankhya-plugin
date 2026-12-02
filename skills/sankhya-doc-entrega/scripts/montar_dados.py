"""Monta o dados.json do documento a partir da pasta versionada do documento.

Uso: python montar_dados.py <pasta> <saida.json> [--rascunho] [--arquivo-saida CAMINHO]

A pasta guarda o texto do documento, uma pasta por documento (por exemplo
docs/entrega/<rotina>/). Ela e a fonte da verdade: o HTML e o DOCX sao saidas
que qualquer pessoa regera a partir dela.

  metadados.json     campos comuns do dados.json (parceiro, nome_customizacao,
                     caminho_sistema...), mais "ordem_fases" (opcional) e
                     "pasta_evidencias" (opcional)
  fases/<fase>.json  o que cada fase acrescenta: "funcionalidades",
                     "checklist_deploy", "limitacoes_gerais" e "observacoes"

Dois devs em fases diferentes editam arquivos diferentes, e o merge nao conflita.
As fases entram na ordem de "ordem_fases" e, no resto, em ordem natural
(F2 antes de F10). Cada funcionalidade sai com "_origem" (arquivo da fase e
posicao), que o importar_estado_html.py usa para gravar o estado de volta.
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _comum import nome_item_checklist

METADADOS = "metadados.json"
PASTA_FASES = "fases"
CHAVES_DE_CONTROLE = ("ordem_fases",)


def _ordem_natural(nome):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", nome)]


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def gravar_json(caminho, dados):
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
        f.write("\n")


def listar_fases(pasta, ordem=None):
    """Caminhos dos arquivos de fase, na ordem declarada e depois a natural."""
    pasta_fases = os.path.join(pasta, PASTA_FASES)
    if not os.path.isdir(pasta_fases):
        return []
    arquivos = sorted((n for n in os.listdir(pasta_fases) if n.lower().endswith(".json")),
                      key=_ordem_natural)
    declarados = [n + ".json" for n in (ordem or [])]
    primeiro = [n for n in declarados if n in arquivos]
    resto = [n for n in arquivos if n not in primeiro]
    return [os.path.join(pasta_fases, n) for n in primeiro + resto]


def _sem_repetir(itens, chave):
    vistos, saida = set(), []
    for item in itens:
        k = chave(item)
        if k not in vistos:
            vistos.add(k)
            saida.append(item)
    return saida


def montar(pasta):
    """dados.json completo: os metadados mais o que cada fase acrescenta."""
    meta = ler_json(os.path.join(pasta, METADADOS))
    dados = {k: v for k, v in meta.items() if k not in CHAVES_DE_CONTROLE}
    checklist = dict(meta.get("checklist_deploy") or {})
    funcionalidades = list(meta.get("funcionalidades") or [])
    limitacoes = list(meta.get("limitacoes_gerais") or [])
    observacoes = [l for l in str(meta.get("observacoes") or "").split("\n") if l.strip()]
    pre = list(checklist.get("pre_requisitos") or [])
    pos = list(checklist.get("pos_deploy") or [])

    for caminho in listar_fases(pasta, meta.get("ordem_fases")):
        fase = ler_json(caminho)
        for indice, func in enumerate(fase.get("funcionalidades") or []):
            funcionalidades.append(dict(func, _origem={"arquivo": caminho, "indice": indice}))
        fase_checklist = fase.get("checklist_deploy") or {}
        pre += fase_checklist.get("pre_requisitos") or []
        pos += fase_checklist.get("pos_deploy") or []
        limitacoes += fase.get("limitacoes_gerais") or []
        observacoes += [l for l in str(fase.get("observacoes") or "").split("\n") if l.strip()]

    chave_item = lambda it: (it.get("tipo", ""), nome_item_checklist(it))
    checklist["pre_requisitos"] = _sem_repetir(pre, chave_item)
    checklist["pos_deploy"] = _sem_repetir(pos, chave_item)
    dados["checklist_deploy"] = checklist
    dados["funcionalidades"] = funcionalidades
    dados["limitacoes_gerais"] = _sem_repetir(limitacoes, lambda l: l)
    dados["observacoes"] = "\n".join(_sem_repetir(observacoes, lambda l: l))
    return dados


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pasta")
    ap.add_argument("saida")
    ap.add_argument("--rascunho", action="store_true",
                    help="documento ainda nao entregue: sem versao nem historico")
    ap.add_argument("--arquivo-saida", help="caminho do HTML ou DOCX a gerar")
    args = ap.parse_args(argv)

    dados = montar(args.pasta)
    if args.arquivo_saida:
        dados["arquivo_saida"] = args.arquivo_saida
    if "arquivo_saida" not in dados:
        sys.exit('Informe "arquivo_saida" no metadados.json ou use --arquivo-saida.')
    dados["rascunho"] = bool(args.rascunho)
    gravar_json(args.saida, dados)
    print(json.dumps({"saida": args.saida, "funcionalidades": len(dados["funcionalidades"]),
                      "rascunho": dados["rascunho"]}))


if __name__ == "__main__":
    main(sys.argv[1:])
