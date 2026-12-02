"""Importa o que foi feito no HTML da entrega de volta para a pasta do documento.

Uso: python importar_estado_html.py <pasta> <arquivo.html> [--pasta-evidencias DIR]

Regerar o documento reconstroi o HTML inteiro a partir do texto da pasta, e o que
a pessoa fez no navegador (status dos testes, imagens anexadas, legendas,
itens do checklist marcados) so existe no HTML exportado. Este script le o
HTML exportado e grava esse estado na pasta, que e a fonte da verdade:

  - status, imagens e legendas de cada teste vao para o fases/<fase>.json da
    fase a que a funcionalidade pertence; as imagens viram arquivos na pasta de
    evidencias, com nome pelo conteudo (reimportar nao duplica);
  - os itens do checklist marcados vao para checklist_deploy.marcados do
    metadados.json.

O teste e achado pelo id do HTML (hom-fc<N>-<M>: N-esima funcionalidade, M-esimo
teste), por isso funcionalidades novas entram no fim da lista.
"""

import argparse
import base64
import hashlib
import json
import mimetypes
import os
import re
import sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _comum import normalizar_travessao
from montar_dados import METADADOS, gravar_json, ler_json, montar

STATUS_VALIDOS = ("pendente", "aprovado", "reprovado")
EXTENSAO_POR_MIME = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif",
                     "image/webp": "webp"}
TAMANHO_HASH = 10


class _LeitorEstado(HTMLParser):
    """Le do HTML exportado so o que a pessoa pode ter alterado."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.casos = {}          # id -> {"status": str, "evidencias": [(src, legenda)]}
        self.checklist = []      # [(nome, marcado)]
        self._pilha = []         # tipo de cada <div> aberto: caso, evid, ck ou None
        self._caso = None
        self._evid = None
        self._ck = None
        self._em_nome_ck = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "div":
            tipo = None
            if "test-case" in classes and a.get("id"):
                tipo, self._caso = "caso", a["id"]
                self.casos[self._caso] = {"status": "pendente", "evidencias": []}
            elif "evidence-item" in classes and self._caso:
                tipo, self._evid = "evid", {"src": "", "legenda": ""}
            elif "ck-item" in classes:
                tipo, self._ck = "ck", {"nome": "", "marcado": False}
            self._pilha.append(tipo)
        elif tag == "button" and "status-btn" in classes and self._caso:
            for s in STATUS_VALIDOS:
                if s in classes:
                    self.casos[self._caso]["status"] = s
        elif tag == "img" and self._evid is not None:
            self._evid["src"] = a.get("src") or ""
        elif tag == "input" and "evidence-caption" in classes and self._evid is not None:
            self._evid["legenda"] = a.get("value") or ""
        elif tag == "input" and "ck-box" in classes and self._ck is not None:
            self._ck["marcado"] = "checked" in a
        elif tag == "span" and "ck-name" in classes and self._ck is not None:
            self._em_nome_ck = True

    def handle_data(self, dados):
        if self._em_nome_ck and self._ck is not None:
            self._ck["nome"] += dados

    def handle_endtag(self, tag):
        if tag == "span":
            self._em_nome_ck = False
        elif tag == "div" and self._pilha:
            tipo = self._pilha.pop()
            if tipo == "evid" and self._caso:
                if self._evid and self._evid["src"]:
                    self.casos[self._caso]["evidencias"].append(
                        (self._evid["src"], self._evid["legenda"]))
                self._evid = None
            elif tipo == "ck" and self._ck is not None:
                self.checklist.append((self._ck["nome"].strip(), self._ck["marcado"]))
                self._ck = None
            elif tipo == "caso":
                self._caso = None


def ler_estado_html(caminho):
    leitor = _LeitorEstado()
    with open(caminho, encoding="utf-8") as f:
        leitor.feed(f.read())
    return {"casos": leitor.casos, "checklist": leitor.checklist}


def _decodificar_data_uri(src):
    """(bytes, extensao) de uma imagem data:, ou None se nao for data URI."""
    m = re.match(r"^data:([\w/+.-]+);base64,(.*)$", src, re.S)
    if not m:
        return None
    mime = m.group(1)
    extensao = EXTENSAO_POR_MIME.get(mime) or (mimetypes.guess_extension(mime) or ".png").lstrip(".")
    return base64.b64decode(m.group(2)), extensao


def _hash(conteudo):
    return hashlib.sha1(conteudo).hexdigest()[:TAMANHO_HASH]


def _arquivos_existentes_por_hash(pasta_evidencias, evidencias):
    """hash do conteudo -> nome, para reaproveitar o arquivo ja declarado no teste."""
    mapa = {}
    for ev in evidencias or []:
        caminho = os.path.join(pasta_evidencias, ev.get("arquivo", ""))
        if os.path.isfile(caminho):
            with open(caminho, "rb") as f:
                mapa[_hash(f.read())] = ev["arquivo"]
    return mapa


def importar(pasta, html, pasta_evidencias=None):
    dados = montar(pasta)
    if not pasta_evidencias:
        pasta_evidencias = dados.get("pasta_evidencias")
    if not pasta_evidencias:
        if "arquivo_saida" not in dados:
            sys.exit('Informe --pasta-evidencias ou "arquivo_saida" no metadados.json.')
        pasta_evidencias = os.path.join(
            os.path.dirname(os.path.abspath(dados["arquivo_saida"])), "evidencias")
    os.makedirs(pasta_evidencias, exist_ok=True)

    estado = ler_estado_html(html)
    funcs = dados["funcionalidades"]
    fases, resumo = {}, {"testes_atualizados": 0, "imagens_gravadas": 0, "ignorados": []}

    for caso, info in estado["casos"].items():
        m = re.match(r"^hom-fc(\d+)-(\d+)$", caso)
        if not m:
            continue
        fi, ti = int(m.group(1)), int(m.group(2))
        if fi > len(funcs) or ti > len(funcs[fi - 1].get("testes") or []):
            resumo["ignorados"].append(caso)
            continue
        origem = funcs[fi - 1].get("_origem")
        if not origem:
            resumo["ignorados"].append(caso)     # funcionalidade veio dos metadados
            continue
        fase = fases.setdefault(origem["arquivo"], ler_json(origem["arquivo"]))
        teste = fase["funcionalidades"][origem["indice"]]["testes"][ti - 1]

        reaproveitaveis = _arquivos_existentes_por_hash(pasta_evidencias, teste.get("evidencias"))
        evidencias = []
        for src, legenda in info["evidencias"]:
            decodificada = _decodificar_data_uri(src)
            if not decodificada:
                continue
            conteudo, extensao = decodificada
            nome = reaproveitaveis.get(_hash(conteudo))
            if not nome:
                nome = "hom-fc%d-%d-%s.%s" % (fi, ti, _hash(conteudo), extensao)
                destino = os.path.join(pasta_evidencias, nome)
                if not os.path.exists(destino):
                    with open(destino, "wb") as f:
                        f.write(conteudo)
                    resumo["imagens_gravadas"] += 1
            evidencias.append({"arquivo": nome, "legenda": normalizar_travessao(legenda)})
        teste["status"] = info["status"]
        teste["evidencias"] = evidencias
        resumo["testes_atualizados"] += 1

    for caminho, fase in fases.items():
        gravar_json(caminho, fase)

    marcados = sorted({nome for nome, marcado in estado["checklist"] if marcado and nome})
    caminho_meta = os.path.join(pasta, METADADOS)
    meta = ler_json(caminho_meta)
    meta.setdefault("checklist_deploy", {})["marcados"] = marcados
    gravar_json(caminho_meta, meta)
    resumo["marcados"] = len(marcados)
    return resumo


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pasta")
    ap.add_argument("html")
    ap.add_argument("--pasta-evidencias")
    args = ap.parse_args(argv)
    print(json.dumps(importar(args.pasta, args.html, args.pasta_evidencias)))


if __name__ == "__main__":
    main(sys.argv[1:])
