"""Inventário de dashboards, relatórios e campos adicionais, comum aos extratores de Addon Studio e de Módulo Java.

Só nome, arquivo, formato e as tabelas que a consulta cita. Não interpreta JavaScript nem desenha o conteúdo.

  - dashboards: `dashboards/` (Addon) ou `Dashboards/` (Módulo Java). `.xml` com raiz <dashboard>, ou `.jsp`/`.html`
    (a pasta `html/` do addon, a pasta `html5/<dash>/` do módulo). O `.zip` do dashboard html5 é o pacote que sobe ao
    Sankhya: abre e compara com o arquivo avulso; igual conta um dashboard só, só o zip lê de dentro, diferente avisa.
  - relatórios: `.jrxml` (Addon: onde estiver, fora de pastas de build; Módulo Java: `Relatorios/`).
  - campos adicionais: campos de tabela nativa que o projeto estende (instância `nativeTable` do dicionário no Addon,
    `metadata.xml` de entidade nativa no Módulo Java). Tabela adicional de Módulo Java leva `AD_` no nome; campo
    adicional em tabela nativa leva `AD_` no nome do campo.
"""

import hashlib
import os
import re
import zipfile

from leitura import PASTAS_IGNORADAS, decodificar, ler, relativo

PASTA_IGNORADA_EXTRA = ".claude"
SUFIXO_DE_LEGADO = "_old"
NOME_DA_PASTA_DE_DASHBOARDS = "dashboards"
NOME_DA_PASTA_DE_RELATORIOS = "relatorios"
EXTENSOES_DE_FRONT = (".jsp", ".html")
RE_FROM = re.compile(r"\bfrom\s+(.+?)(?=\b(?:where|group|order|having|join|union|left|right|inner|outer|full|cross|on)\b|[;)]|$)",
                     re.I | re.S)
RE_JOIN = re.compile(r"\bjoin\s+([A-Za-z_][\w$.]*)", re.I)
RE_NOME_DE_TABELA = re.compile(r"[A-Za-z_][\w$.]*")
RE_TITULO_HTML = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
RE_RAIZ_DASHBOARD = re.compile(r"<dashboard\b([^>]*)>", re.I)
RE_ATRIBUTO = r'\b%s\s*=\s*"([^"]*)"'
RE_EXPRESSAO = re.compile(r"<expression\b[^>]*>(.*?)</expression>", re.I | re.S)
RE_ENTRY_POINT = re.compile(RE_ATRIBUTO % "entryPoint", re.I)
RE_NOME_DO_RELATORIO = re.compile(r"<jasperReport\b[^>]*?\sname=\"([^\"]+)\"", re.I | re.S)
RE_CONSULTA_DO_RELATORIO = re.compile(r"<queryString\b[^>]*>(.*?)</queryString>", re.I | re.S)
RE_CDATA = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)


def _percorrer(base):
    """Caminhos de arquivo sob `base`, em ordem estável, sem pastas de build, de legado (`*_old`) nem `.claude`."""
    achados = []
    for pasta, dirs, nomes in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in PASTAS_IGNORADAS and d != PASTA_IGNORADA_EXTRA
                         and not d.lower().endswith(SUFIXO_DE_LEGADO))
        achados += [os.path.join(pasta, n) for n in sorted(nomes)]
    return achados


def _pasta_da_raiz(raiz, nome):
    """Caminho da pasta `nome` na raiz do projeto, sem diferenciar maiúsculas (dashboards/ no addon, Dashboards/ no módulo)."""
    for entrada in sorted(os.listdir(raiz)):
        if entrada.lower() == nome and os.path.isdir(os.path.join(raiz, entrada)):
            return os.path.join(raiz, entrada)
    return None


def tabelas_citadas(texto):
    """Nomes em maiúsculas depois de FROM (inclusive a lista `FROM A, B`) e de JOIN. O chamador filtra pelo que é tabela
    do projeto ou nativa: texto de HTML também tem "from"."""
    nomes = set(RE_JOIN.findall(texto))
    for trecho in RE_FROM.findall(texto):
        for parte in trecho.split(","):
            nome = RE_NOME_DE_TABELA.match(parte.strip())
            if nome:
                nomes.add(nome.group(0))
    return sorted({n.split(".")[-1].upper() for n in nomes})


def _sem_cdata(texto):
    return RE_CDATA.sub(lambda m: m.group(1), texto)


def _hash(dados):
    return hashlib.sha256(dados).hexdigest()


def _titulo_do_html(texto):
    achado = RE_TITULO_HTML.search(texto)
    return " ".join(achado.group(1).split()) if achado else ""


def _dashboards_xml(raiz, arquivos_da_pasta):
    """Um dashboard por `.xml` de raiz <dashboard>. Devolve (dashboards, nomes dos arquivos de front que eles já citam)."""
    dashboards, citados = [], set()
    for caminho in arquivos_da_pasta:
        if not caminho.lower().endswith(".xml"):
            continue
        texto = ler(caminho)
        raiz_xml = RE_RAIZ_DASHBOARD.search(texto)
        if not raiz_xml:
            continue
        titulo = re.search(RE_ATRIBUTO % "titulo", raiz_xml.group(1))
        grupo = re.search(RE_ATRIBUTO % "grupo", raiz_xml.group(1))
        nome = titulo.group(1).strip() if titulo and titulo.group(1).strip() else os.path.splitext(os.path.basename(caminho))[0]
        citados |= {os.path.basename(p) for p in RE_ENTRY_POINT.findall(texto)}
        dashboards.append({"nome": nome, "descricao": grupo.group(1).strip() if grupo else "", "formato": "xml",
                           "arquivos": [relativo(raiz, caminho)], "pacote": "", "avisos": [],
                           "_texto": "\n".join(_sem_cdata(e) for e in RE_EXPRESSAO.findall(texto))})
    return dashboards, citados


def _dashboards_de_front(raiz, arquivos_da_pasta, citados):
    """Um dashboard por `.jsp`/`.html` avulso e por zip sem avulso; o zip é conferido com o avulso de mesmo nome."""
    unidades = {}                                              # (pasta, nome sem extensão) -> dashboard
    for caminho in arquivos_da_pasta:
        nome = os.path.basename(caminho)
        if not nome.lower().endswith(EXTENSOES_DE_FRONT) or nome in citados:
            continue
        texto = ler(caminho)
        chave = (os.path.dirname(caminho), os.path.splitext(nome)[0])
        unidades[chave] = {"nome": _titulo_do_html(texto) or os.path.basename(os.path.dirname(caminho)) or chave[1],
                           "descricao": "", "formato": os.path.splitext(nome)[1].lstrip(".").lower(),
                           "arquivos": [relativo(raiz, caminho)], "pacote": "", "avisos": [], "_texto": texto,
                           "_hash": _hash(texto.encode("utf-8"))}
    for caminho in arquivos_da_pasta:
        if caminho.lower().endswith(".zip"):
            _conferir_zip(raiz, caminho, unidades, citados)
    return [{k: v for k, v in u.items() if k != "_hash"} for u in unidades.values()]


def _conferir_zip(raiz, caminho, unidades, citados):
    try:
        zip_aberto = zipfile.ZipFile(caminho)
    except zipfile.BadZipFile:
        return
    with zip_aberto:
        for entrada in zip_aberto.infolist():
            nome = os.path.basename(entrada.filename)
            if entrada.is_dir() or not nome.lower().endswith(EXTENSOES_DE_FRONT) or nome in citados:
                continue
            texto = decodificar(zip_aberto.read(entrada))
            chave = (os.path.dirname(caminho), os.path.splitext(nome)[0])
            pacote = relativo(raiz, caminho)
            unidade = unidades.get(chave)
            if unidade is None:                                # só o zip: lê de dentro, em memória
                unidades[chave] = {"nome": _titulo_do_html(texto) or chave[1], "descricao": "",
                                   "formato": os.path.splitext(nome)[1].lstrip(".").lower(),
                                   "arquivos": ["%s!%s" % (pacote, entrada.filename)], "pacote": pacote, "avisos": [],
                                   "_texto": texto, "_hash": _hash(texto.encode("utf-8"))}
                continue
            unidade["pacote"] = pacote
            if unidade["_hash"] != _hash(texto.encode("utf-8")):
                unidade["avisos"].append("%s e %s divergem: pode haver versão desatualizada (leitura pelo arquivo avulso)"
                                         % (pacote, unidade["arquivos"][0]))


def extrair_dashboards(raiz):
    """Nós `dashboard:<nome>`. `_texto` leva as consultas, para o chamador achar as tabelas (e é retirado por ele)."""
    pasta = _pasta_da_raiz(raiz, NOME_DA_PASTA_DE_DASHBOARDS)
    if not pasta:
        return []
    arquivos_da_pasta = _percorrer(pasta)
    xml, citados = _dashboards_xml(raiz, arquivos_da_pasta)
    achados = xml + _dashboards_de_front(raiz, arquivos_da_pasta, citados)
    return _como_nos(achados, "dashboard", "front")


def extrair_relatorios(raiz, tipo):
    """Nós `relatorio:<nome>`, um por `.jrxml`: do `Relatorios/` no Módulo Java, de qualquer pasta (fora de build) no Addon."""
    base = _pasta_da_raiz(raiz, NOME_DA_PASTA_DE_RELATORIOS) if tipo == "modulo-java" else raiz
    if not base:
        return []
    achados = []
    for caminho in _percorrer(base):
        if not caminho.lower().endswith(".jrxml"):
            continue
        texto = ler(caminho)
        nome = RE_NOME_DO_RELATORIO.search(texto)
        achados.append({"nome": nome.group(1) if nome else os.path.splitext(os.path.basename(caminho))[0],
                        "descricao": relativo(raiz, os.path.dirname(caminho)), "formato": "jrxml",
                        "arquivos": [relativo(raiz, caminho)], "pacote": "", "avisos": [],
                        "_texto": "\n".join(_sem_cdata(q) for q in RE_CONSULTA_DO_RELATORIO.findall(texto))})
    return _como_nos(achados, "relatorio", "front")


def _como_nos(achados, prefixo, camada):
    """Dá id único (nome repetido ganha o arquivo entre parênteses) e o formato de nó do grafo."""
    repeticoes = {}
    for a in achados:
        repeticoes[a["nome"]] = repeticoes.get(a["nome"], 0) + 1
    nos = []
    for a in sorted(achados, key=lambda x: (x["nome"].lower(), x["arquivos"][0])):
        nome = a["nome"]
        if repeticoes[nome] > 1:
            nome = "%s (%s)" % (nome, os.path.basename(a["arquivos"][0].split("!")[0]))
        nos.append(dict(a, id="%s:%s" % (prefixo, nome), nome=nome, tipo=prefixo, camada=camada, tabelas=[]))
    return nos


def _prefixo_do_addon(tabelas):
    """Prefixo das tabelas do próprio addon (PRE_ em PRE_PRENFEPRO): o mais comum antes do primeiro `_`. '' se não há."""
    prefixos = {}
    for t in tabelas:
        if t.get("tipo") in ("tabela", "view") and "_" in t["nome"]:
            prefixo = t["nome"].split("_", 1)[0] + "_"
            prefixos[prefixo] = prefixos.get(prefixo, 0) + 1
    return max(prefixos, key=prefixos.get) if prefixos else ""


def campos_adicionais(tabelas, origem):
    """Nós `campo:<ENTIDADE>.<CAMPO>` dos campos que o projeto acrescenta a tabela nativa (tipo `nativa`).

    Módulo Java (`metadados`): campo com `AD_` na entidade nativa. Addon (`dicionario`): a instância nativa também
    lista campos nativos só para referência (CODEMP), então só conta o campo com o prefixo do addon (PRE_ENVIADA);
    sem prefixo inferível, nenhum."""
    prefixo = "AD_" if origem == "metadados" else _prefixo_do_addon(tabelas)
    nos = []
    for t in tabelas:
        if t.get("tipo") != "nativa" or not prefixo:
            continue
        for c in t["campos"]:
            if not c["nome"].upper().startswith(prefixo):
                continue
            nos.append({"id": "campo:%s.%s" % (t["nome"], c["nome"]), "nome": c["nome"], "entidade": t["nome"],
                        "descricao": c["descricao"], "tipoDado": c["tipoDado"], "tamanho": c["tamanho"],
                        "obrigatorio": c["obrigatorio"], "camada": "banco", "tipo": "campo", "origem": origem,
                        "arquivo": t.get("arquivo", "")})
    return nos
