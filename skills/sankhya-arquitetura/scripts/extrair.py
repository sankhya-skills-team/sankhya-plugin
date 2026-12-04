"""Extrai o mapa técnico de um Addon Studio a partir do código, sem modelo e sem rede.

Uso: python extrair.py <raiz do projeto> <saida.json>

Lê, só leitura:
  - datadictionary/*.xml  tabelas, views, instâncias, relações, campos, abas e grupos
  - datadictionary/menu.xml  telas (<ui>) e cadastros (<dynamicForm>)
  - vc/**/html5/<Tela>/  chamadas de serviço das telas
  - **/src/main/java/**/*.java  @Controller, @Listener, @Job, @ActionButton, @BusinessRule,
    @Service, dependências entre classes, acesso a tabelas e mensagens de bloqueio

O resultado é um grafo: nós (tela, cadastro, servico, classe, tabela) e arestas
(chama, usa, acessa, observa, relaciona), cada um com a camada (front, backend, banco).
Fato extraído do código, nunca inventado: o que é heurístico traz "certeza": "provavel".
Os ids são estáveis (tabela:KMBS_MODELCODE, servico:ModelCodeControllerSP,
classe:br.com.x.ModelCodeController, tela:ImportacaoModelCode), para o processo.json
ancorar nos nós.
"""

import ast
import json
import operator
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fluxo
import inventario
import modulo_java
from leitura import (PASTAS_IGNORADAS, analisar_sql, arquivos, criacoes_de_objeto, decodificar, eh_tabela_nativa_em_sql,
                     ler, relativo)
from leitura import primeira_frase as _primeira_frase

VERSAO_EXTRATOR = 2
ANOTACOES_DE_OBJETO = ("Controller", "Service", "Listener", "Job", "ActionButton", "BusinessRule", "Callback")
# Tabelas nativas do Sankhya pelo prefixo do módulo: evita tomar qualquer sigla em maiúsculas por tabela.
RE_TABELA_NATIVA = re.compile(r"^(?:AD_[A-Z0-9_]{3,}|T(?:GF|SI|FP|CS|CB|GW|ZB|LO|CI|RM)[A-Z0-9]{3,})$")
RE_IMPORT_ESTATICO = re.compile(r"import\s+static\s+[\w.]*?(\w+)\.(\w+|\*)\s*;")
RE_CONSTANTE = re.compile(r"static\s+final\s+String\s+(\w+)\s*=\s*\"([^\"]*)\"")
RE_PARAMETRO_DO_SISTEMA = re.compile(r"MGECoreParameter\s*\.\s*\w+\s*\(\s*(\"(?:[^\"\\]|\\.)*\"|\w+)")
RE_REFERENCIA_ESTATICA = re.compile(r"\b([A-Z]\w+)\.([A-Z][A-Z0-9_]*)\b")
RE_LIMITE = re.compile(r"static\s+final\s+(?:int|long)\s+(\w+)\s*=\s*([0-9_]+(?:\s*\*\s*[0-9_]+)*)[lL]?\s*;")
RE_CLASSE = re.compile(r"\b[A-Z][A-Za-z0-9_]{2,}\b")
RE_LITERAL = re.compile(r'"([^"\\\n]{2,80})"')
RE_JAVADOC_DA_CLASSE = re.compile(
    r"/\*\*((?:(?!\*/).)*)\*/\s*(?:@\w+(?:\([^)]*\))?\s*)*(?:public\s+|final\s+|abstract\s+)*(?:class|interface)\s+", re.S)
RE_ROTULO_NA_ANOTACAO = re.compile(r'\b(?:value|name|description|label|title)\s*=\s*("([^"]+)"|(\w+))')
RE_JAVADOC_DO_METODO = re.compile(
    r"/\*\*((?:(?!\*/).)*)\*/\s*(?:@\w+(?:\([^)]*\))?\s*)*public\s+(?!static|class|interface|enum)[\w<>\[\], .?]+\s+(\w+)\s*\(", re.S)
RE_PACOTE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.M)
RE_METODO_PUBLICO = re.compile(r"^ {4}public\s+(?!static|class|interface|enum)[\w<>\[\], .?]+\s+(\w+)\s*\(", re.M)


# ── Dicionário de dados ────────────────────────────────────────────

def _texto(el, tag):
    achado = el.find(tag)
    return (achado.text or "").strip() if achado is not None else ""


def _campos(el):
    saida = []
    for c in el.findall("./fields/field"):
        saida.append({
            "nome": c.get("name", ""), "descricao": _texto(c, "description"),
            "tipoDado": c.get("dataType", ""), "tamanho": c.get("size", ""),
            "obrigatorio": c.get("nullable") == "N", "somenteLeitura": c.get("readOnly") == "S",
            "aba": c.get("UITabName", ""), "grupo": c.get("UIGroupName", ""),
            "alvoInstancia": c.get("targetInstance", ""), "alvoCampo": c.get("targetField", ""),
        })
    return saida


def _relacoes(instancia):
    saida = []
    for r in instancia.findall("./relationShip/relation"):
        saida.append({
            "entidade": r.get("entityName", ""), "tipo": r.get("relation", ""),
            "campos": [{"local": f.get("localName", ""), "alvo": f.get("targetName", "")}
                       for f in r.findall("./fields/field")],
        })
    return saida


def extrair_dicionario(raiz):
    """Tabelas (tabela, view, nativa) com instâncias, relações e campos."""
    tabelas = []
    for caminho in arquivos(os.path.join(raiz, "datadictionary"), lambda c: c.lower().endswith(".xml")):
        if os.path.basename(caminho).lower() == "menu.xml":
            continue
        try:
            raiz_xml = ET.fromstring(decodificar(open(caminho, "rb").read()).encode("utf-8")
                                     .replace(b'encoding="iso-8859-1"', b'encoding="utf-8"')
                                     .replace(b'encoding="ISO-8859-1"', b'encoding="utf-8"'))
        except ET.ParseError:
            continue
        for el in raiz_xml:
            tipo = {"table": "tabela", "view": "view", "nativeTable": "nativa"}.get(el.tag)
            if not tipo:
                continue
            instancias = []
            for inst in el.findall("./instances/instance") + el.findall("./instances/nativeInstance"):
                instancias.append({"nome": inst.get("name", ""), "descricao": _texto(inst, "description"),
                                   "nativa": inst.tag == "nativeInstance", "relacoes": _relacoes(inst)})
            nome = el.get("name", "")
            tabelas.append({
                "id": "tabela:" + nome, "nome": nome, "descricao": _texto(el, "description"), "tipo": tipo,
                "camada": "banco", "arquivo": relativo(raiz, caminho),
                "chave": [f.get("name", "") for f in el.findall("./primaryKey/field")],
                "instancias": instancias, "campos": _campos(el),
            })
    return tabelas


# ── Scripts de banco ───────────────────────────────────────────────

TIPOS_DE_OBJETO_SEM_CHAMADA = {"INDEX", "TABLE", "COLUMN", "SEQUENCE", "SCRIPT"}   # ninguém "chama" índice nem carga de tabela
RE_COMENTARIO_DO_SCRIPT = re.compile(r"<!--(.*?)-->", re.S)


def extrair_dbscripts(raiz):
    """Objetos de banco declarados em dbscripts/*.xml (<sql nomeObjeto tipoObjeto nomeTabela descricao executar>).
    O mesmo objeto em vários scripts vira um nó só, com a lista de scripts."""
    objetos = {}
    for caminho in arquivos(raiz, lambda c: "/dbscripts/" in "/" + c.replace(os.sep, "/") and c.lower().endswith(".xml")):
        texto = ler(caminho)
        titulo = RE_COMENTARIO_DO_SCRIPT.search(texto)
        titulo = " ".join((titulo.group(1).split("\n\n")[0] if titulo else "").split())
        try:
            xml = ET.fromstring(re.sub(r'encoding="[^"]*"', 'encoding="utf-8"', texto, count=1).encode("utf-8"))
        except ET.ParseError:
            continue
        for sql in xml.iter("sql"):
            nome = sql.get("nomeObjeto")
            if not nome:
                continue
            no = objetos.setdefault(nome, {
                "id": "objeto:" + nome, "nome": nome, "tipoObjeto": (sql.get("tipoObjeto") or "").upper(),
                "tabela": sql.get("nomeTabela", ""), "descricao": sql.get("descricao", ""), "camada": "banco",
                "scripts": [], "dialetos": [], "executar": sql.get("executar", "")})
            script = {"arquivo": relativo(raiz, caminho), "ordem": sql.get("ordem", ""), "titulo": titulo}
            if script not in no["scripts"]:
                no["scripts"].append(script)
            for dialeto in ("oracle", "mssql"):
                if sql.find(dialeto) is not None and dialeto not in no["dialetos"]:
                    no["dialetos"].append(dialeto)
    return list(objetos.values())


def extrair_sql_de_recursos(raiz):
    """Arquivos .sql em pastas resources/, que o código Java carrega pelo nome. O id usa o caminho a partir de
    resources/ (o mesmo que o código escreve): objeto:sql/consulta.sql. `_palavras` serve ao montar() achar as tabelas."""
    nos = []
    for caminho in arquivos(raiz, lambda c: c.lower().endswith(".sql") and "/resources/" in "/" + c.replace(os.sep, "/")):
        texto = ler(caminho)
        caminho_no_recurso = relativo(raiz, caminho).replace(os.sep, "/").split("resources/", 1)[-1]
        descricao, operacoes, palavras, limpo = analisar_sql(texto)
        nos.append({"id": "objeto:" + caminho_no_recurso, "nome": os.path.basename(caminho), "tipoObjeto": "SQL",
                    "origem": "recurso", "tabela": "", "descricao": descricao, "camada": "backend" if False else "banco",
                    "dialetos": [], "executar": "", "operacoes": operacoes, "tabelas": [], "linhas": texto.count("\n") + 1,
                    "cria": [{"tipo": t, "nome": n} for t, n, _ in criacoes_de_objeto(limpo)],
                    "scripts": [{"arquivo": relativo(raiz, caminho), "ordem": "", "titulo": ""}],
                    "_palavras": palavras})
    return nos

# ── Menu e telas ───────────────────────────────────────────────────

def extrair_menu(raiz):
    """Itens do menu.xml: telas HTML5 (<ui>) e cadastros (<dynamicForm>)."""
    caminho = os.path.join(raiz, "datadictionary", "menu.xml")
    if not os.path.exists(caminho):
        return []
    xml = ET.fromstring(ler(caminho).encode("utf-8").replace(b'encoding="ISO-8859-1"', b'encoding="utf-8"')
                        .replace(b'encoding="iso-8859-1"', b'encoding="utf-8"'))
    itens = []

    def visitar(el, pasta):
        for filho in el:
            if filho.tag == "folder":
                visitar(filho, pasta + [filho.get("description", "")])
            elif filho.tag in ("ui", "dynamicForm"):
                url = filho.get("url", "")
                nome_tela = re.sub(r"\.xhtml5?$", "", url.rsplit("/", 1)[-1]) if url else ""
                itens.append({
                    "id": ("tela:" + nome_tela) if filho.tag == "ui" else "cadastro:" + filho.get("id", ""),
                    "menuId": filho.get("id", ""), "tipo": "tela" if filho.tag == "ui" else "cadastro",
                    "camada": "front", "descricao": filho.get("description", ""),
                    "pasta": " > ".join(p for p in pasta if p), "url": url,
                    "instancia": filho.get("instance", ""),
                })
            else:
                visitar(filho, pasta)

    for menu in xml.findall("menu"):
        visitar(menu, [])
    return itens


def extrair_telas_html5(raiz):
    """Telas em .../html5/<Tela>/: arquivos e texto, para achar chamadas de serviço."""
    telas = {}
    for caminho in arquivos(raiz, lambda c: "/html5/" in c.replace(os.sep, "/")
                            and c.lower().endswith((".js", ".html", ".body", ".include"))):
        partes = caminho.replace(os.sep, "/").split("/html5/", 1)[1].split("/")
        if len(partes) < 2:
            continue
        nome = partes[0]
        tela = telas.setdefault(nome, {"id": "tela:" + nome, "camada": "front", "arquivos": [], "_texto": ""})
        tela["arquivos"].append(relativo(raiz, caminho))
        if caminho.lower().endswith(".js"):
            tela["_texto"] += ler(caminho)
    return telas


# ── Java ───────────────────────────────────────────────────────────

def _parametros_da_anotacao(fonte, inicio):
    """Texto entre os parênteses balanceados que começam em `inicio`, ou ''."""
    if inicio >= len(fonte) or fonte[inicio] != "(":
        return ""
    nivel = 0
    for i in range(inicio, min(len(fonte), inicio + 600)):
        if fonte[i] == "(":
            nivel += 1
        elif fonte[i] == ")":
            nivel -= 1
            if nivel == 0:
                return fonte[inicio + 1:i]
    return ""


RE_INICIO_EXCECAO = re.compile(r"new\s+\w*Exception\s*\(")
RE_PEDACO_DA_MENSAGEM = re.compile(r'\s*(?:"((?:[^"\\]|\\.)*)"|([\w.]+)(?:\s*/\s*([\w.]+))?(?:\([^()]*\))?)\s*(?:\+|$)')
TAMANHO_MINIMO_DA_MENSAGEM = 6
MARCA_DE_VALOR_VARIAVEL = "…"


def _valor_da_constante(nome, divisor, constantes):
    """Valor da constante citada (ou da divisão de duas constantes numéricas); reticências se não for conhecida."""
    valor = constantes.get(nome.split(".")[-1])
    if valor is None:
        return MARCA_DE_VALOR_VARIAVEL
    if divisor is None:
        return valor
    outro = constantes.get(divisor.split(".")[-1], "")
    if valor.isdigit() and outro.isdigit() and int(outro):
        return str(int(valor) // int(outro))
    return MARCA_DE_VALOR_VARIAVEL


def _argumento_da_chamada(fonte, abre_parenteses):
    """Texto entre os parênteses balanceados da chamada, sem contar parênteses dentro de texto literal."""
    nivel, em_texto, i = 0, False, abre_parenteses
    while i < len(fonte) and i < abre_parenteses + 800:
        c = fonte[i]
        if em_texto:
            i += 2 if c == "\\" else 1
            em_texto = not (c == '"')
            continue
        if c == '"':
            em_texto = True
        elif c == "(":
            nivel += 1
        elif c == ")":
            nivel -= 1
            if nivel == 0:
                return fonte[abre_parenteses + 1:i]
        i += 1
    return ""


def _mensagens(fonte, constantes):
    """Mensagens de `new XException("texto" + CONSTANTE + variavel)`. Constante conhecida entra com o valor,
    variável vira reticências: a mensagem sai inteira, nunca cortada no primeiro pedaço de texto."""
    achadas = []
    for m in RE_INICIO_EXCECAO.finditer(fonte):
        argumento = _argumento_da_chamada(fonte, m.end() - 1)
        pedacos, posicao = [], 0
        while posicao < len(argumento) and (p := RE_PEDACO_DA_MENSAGEM.match(argumento, posicao)):
            texto, nome, divisor = p.group(1), p.group(2), p.group(3)
            pedacos.append(texto.replace('\\"', '"') if texto is not None else _valor_da_constante(nome, divisor, constantes))
            posicao = p.end()
        if posicao < len(argumento):                    # expressão que não sei ler (ternário etc.): o que veio antes e reticências
            pedacos.append(MARCA_DE_VALOR_VARIAVEL)
        mensagem = re.sub(re.escape(MARCA_DE_VALOR_VARIAVEL) + "+", MARCA_DE_VALOR_VARIAVEL, "".join(pedacos)).strip()
        if pedacos and pedacos[0] != MARCA_DE_VALOR_VARIAVEL \
                and len(mensagem.replace(MARCA_DE_VALOR_VARIAVEL, "")) >= TAMANHO_MINIMO_DA_MENSAGEM:
            achadas.append(mensagem)
    return achadas


RE_LIMITE_COM_EXPRESSAO = re.compile(r"static\s+final\s+(?:int|long)\s+(\w+)\s*=\s*([^;\"]+);")
OPERADORES_DE_LIMITE = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.FloorDiv: operator.floordiv}
PASSADAS_DE_LIMITES = 5      # constante que depende de constante que depende de constante: quantas voltas valem a pena


def _calcular_inteiro(texto):
    """Valor de uma expressão só com inteiros e + - * / (divisão inteira, como em Java); None se tiver outra coisa."""
    texto = re.sub(r"(?<=\d)_(?=\d)", "", texto)
    texto = re.sub(r"(?<=\d)[lL]\b", "", texto).replace("/", "//")
    try:
        arvore = ast.parse(texto.strip(), mode="eval")
    except SyntaxError:
        return None

    def calcular(no):
        if isinstance(no, ast.Expression):
            return calcular(no.body)
        if isinstance(no, ast.Constant) and type(no.value) is int:
            return no.value
        if isinstance(no, ast.BinOp) and type(no.op) in OPERADORES_DE_LIMITE:
            return OPERADORES_DE_LIMITE[type(no.op)](calcular(no.left), calcular(no.right))
        raise ValueError(texto)
    try:
        return calcular(arvore)
    except (ValueError, ZeroDivisionError):
        return None


def _resolver_limites(classes):
    """Completa `limites` com as constantes definidas por expressão (20 * BYTES_POR_MB, Outra.LIMITE): troca os nomes
    pelos valores já conhecidos, da própria classe ou qualificados, e repete até não achar mais nenhum."""
    por_nome = {c["nome"]: c for c in classes}
    pendentes = {c["nome"]: {n: e for n, e in c.pop("_expressoes").items() if n not in c["limites"]} for c in classes}
    for _ in range(PASSADAS_DE_LIMITES):
        resolveu = False
        for nome, expressoes in pendentes.items():
            conhecidos = por_nome[nome]["limites"]
            for constante, expressao in list(expressoes.items()):
                def valor_qualificado(m):
                    dono = por_nome.get(m.group(1))
                    return str(dono["limites"].get(m.group(2), m.group(0))) if dono else m.group(0)
                texto = re.sub(r"\b([A-Z]\w*)\.([A-Z][A-Z0-9_]*)\b", valor_qualificado, expressao)
                texto = re.sub(r"\b[A-Z][A-Z0-9_]*\b", lambda m: str(conhecidos.get(m.group(0), m.group(0))), texto)
                valor = _calcular_inteiro(texto)
                if valor is not None:
                    conhecidos[constante] = valor
                    del expressoes[constante]
                    resolveu = True
        if not resolveu:
            break


def _constantes_de_texto(fonte):
    """Constantes String e numéricas da classe, como texto, para montar mensagens concatenadas."""
    constantes = dict(RE_CONSTANTE.findall(fonte))
    constantes.update({nome: str(_produto(valor)) for nome, valor in RE_LIMITE.findall(fonte)})
    return constantes


def _produto(expressao):
    """Valor de uma constante numérica literal (4 * 1024 * 1024): só dígitos e multiplicação."""
    resultado = 1
    for fator in expressao.replace("_", "").split("*"):
        resultado *= int(fator)
    return resultado


def _primeira_frase_do_javadoc(fonte):
    """Primeira frase do Javadoc da classe; vazio se não houver."""
    m = RE_JAVADOC_DA_CLASSE.search(fonte)
    return _primeira_frase(m.group(1)) if m else ""


def _frases_dos_metodos(fonte):
    """{método público: primeira frase do Javadoc}. Diz o que cada chamada do serviço faz, campo a campo."""
    return {m.group(2): frase for m in RE_JAVADOC_DO_METODO.finditer(fonte) if (frase := _primeira_frase(m.group(1)))}


def _rotulo_do_botao(anotacao, constantes_de_texto, fonte):
    """Texto do botão de ação: atributo da anotação (literal ou constante) ou, sem ele, o Javadoc da classe.
    Botão que roda procedure costuma só descrever o botão no Javadoc."""
    texto = anotacao["texto"]
    atributo = RE_ROTULO_NA_ANOTACAO.search(texto)
    if atributo and atributo.group(2):
        return atributo.group(2)
    if atributo and atributo.group(3) in constantes_de_texto:
        return constantes_de_texto[atributo.group(3)]
    posicional = re.match(r'\s*"([^"]+)"', texto)           # @ActionButton("Texto")
    if posicional:
        return posicional.group(1)
    return _primeira_frase_do_javadoc(fonte)


def _anotacoes(fonte):
    achadas = []
    for m in re.finditer(r"@(" + "|".join(ANOTACOES_DE_OBJETO) + r")\b\s*", fonte):
        params = _parametros_da_anotacao(fonte, m.end())
        item = {"tipo": m.group(1).lower(), "texto": params.strip()}
        nome_servico = re.search(r'serviceName\s*=\s*"([^"]+)"', params)
        if nome_servico:
            item["serviceName"] = nome_servico.group(1)
        instancias = re.search(r"instanceNames\s*=\s*(\{[^}]*\}|\"[^\"]+\")", params)
        if instancias:
            item["instanceNames"] = re.findall(r'"([^"]+)"', instancias.group(1))
        achadas.append(item)
    return achadas


def extrair_java(raiz, tipo="addon", registros_por_classe=None):
    """Classes de produção com anotações (Addon) ou interfaces de Módulo Java, métodos de controller, mensagens e
    referências. No Módulo Java o registro de botões e eventos vem do metadata.xml (`registros_por_classe`)."""
    classes = []
    if tipo == "modulo-java":
        eh_producao = lambda c: c.endswith(".java") and "/test/" not in c.replace(os.sep, "/").lower()
    else:
        eh_producao = lambda c: c.endswith(".java") and "/src/main/java/" in c.replace(os.sep, "/")
    for caminho in arquivos(raiz, eh_producao):
        fonte = ler(caminho)
        pacote = (RE_PACOTE.search(fonte) or [None, ""])[1]
        nome = os.path.basename(caminho)[:-5]
        anotacoes = _anotacoes(fonte)
        extras = {}
        if tipo == "modulo-java":
            por_interface, extras = modulo_java.classificar(
                fonte, fluxo.mascarar(fonte), nome, "%s.%s" % (pacote, nome), registros_por_classe or {},
                _primeira_frase_do_javadoc)
            anotacoes = anotacoes + por_interface
        classes.append({
            "id": "classe:%s.%s" % (pacote, nome) if pacote else "classe:" + nome,
            "nome": nome, "pacote": pacote, "arquivo": relativo(raiz, caminho), "camada": "backend",
            "linhas": fonte.count("\n") + 1, "anotacoes": anotacoes,
            "metodos": RE_METODO_PUBLICO.findall(fonte) if any(a["tipo"] == "controller" for a in anotacoes) else [],
            "descricoesDosMetodos": _frases_dos_metodos(fonte) if any(a["tipo"] == "controller" for a in anotacoes) else {},
            "mensagens": _mensagens(fonte, _constantes_de_texto(fonte)),
            "limites": {n: _produto(v) for n, v in RE_LIMITE.findall(fonte)},
            "_expressoes": dict(RE_LIMITE_COM_EXPRESSAO.findall(fonte)),
            "_fonte": fonte,
        })
        classes[-1].update(extras)
        botao = next((a for a in anotacoes if a["tipo"] == "actionbutton"), None)
        if botao and tipo == "addon":
            classes[-1]["botao"] = True
            classes[-1]["descricao"] = _rotulo_do_botao(botao, dict(RE_CONSTANTE.findall(fonte)), fonte)
    return classes


def _grupo(pacote, prefixo_comum):
    """Segmento seguinte ao prefixo comum dos pacotes: a rotina (modelcode, apaapb, shared)."""
    resto = pacote[len(prefixo_comum):].lstrip(".") if pacote.startswith(prefixo_comum) else pacote
    return resto.split(".")[0] if resto else ""


def _prefixo_comum(pacotes):
    pacotes = [p.split(".") for p in pacotes if p]
    if not pacotes:
        return ""
    comum = pacotes[0]
    for p in pacotes[1:]:
        i = 0
        while i < min(len(comum), len(p)) and comum[i] == p[i]:
            i += 1
        comum = comum[:i]
    return ".".join(comum)


# ── Grafo ──────────────────────────────────────────────────────────

class Grafo:
    def __init__(self):
        self.nos = {}
        self.arestas = []
        self._vistas = set()

    def no(self, no):
        self.nos.setdefault(no["id"], no)
        return self.nos[no["id"]]

    def aresta(self, de, para, tipo, **extra):
        chave = (de, para, tipo, extra.get("detalhe", ""))
        if de == para or chave in self._vistas:
            return
        self._vistas.add(chave)
        self.arestas.append(dict({"de": de, "para": para, "tipo": tipo}, **extra))


def montar(raiz, tipo=None):
    tipo = tipo or detectar_tipo(raiz)
    metadados = {"aliases": {}}
    if tipo == "modulo-java":
        metadados = modulo_java.extrair_metadados(raiz)
        tabelas, menu, telas = metadados["tabelas"], metadados["cadastros"], {}
        classes = extrair_java(raiz, tipo, {r["classe"]: r for r in metadados["registros"]})
    else:
        tabelas = extrair_dicionario(raiz)
        menu = extrair_menu(raiz)
        telas = extrair_telas_html5(raiz)
        classes = extrair_java(raiz)
    _resolver_limites(classes)
    grafo = Grafo()

    # instância -> id da tabela (a instância é o nome usado em listeners, relações e JAPE)
    instancia_para_tabela = {}
    for t in tabelas:
        grafo.no(t)
        instancia_para_tabela[t["nome"]] = t["id"]
        for inst in t["instancias"]:
            instancia_para_tabela[inst["nome"]] = t["id"]

    campos_adicionais = inventario.campos_adicionais(tabelas, "metadados" if tipo == "modulo-java" else "dicionario")
    campos_por_nome = {}                   # nome do campo -> ids (o mesmo AD_X pode estar em mais de uma entidade)
    for campo in campos_adicionais:
        grafo.no(campo)
        campos_por_nome.setdefault(campo["nome"], []).append(campo["id"])

    def tabela_de(nome):
        """Id da tabela para uma instância ou tabela, criando um nó 'externa' se não é conhecida."""
        if nome in instancia_para_tabela:
            return instancia_para_tabela[nome]
        id_ = "tabela:" + nome
        grafo.no({"id": id_, "nome": nome, "descricao": "", "tipo": "externa", "camada": "banco",
                  "instancias": [], "campos": [], "chave": []})
        instancia_para_tabela[nome] = id_
        return id_

    if tipo == "modulo-java":              # instância citada em relação, em constante ou no Javadoc da classe -> tabela real
        aliases = dict(modulo_java.aliases_das_entidades_java([c["_fonte"] for c in classes]), **metadados["aliases"])
        aliases.update({c["entidade"]: c["tabelaDaEntidade"] for c in classes if c.get("tabelaDaEntidade")})
        for alias, tabela in aliases.items():
            if alias not in instancia_para_tabela:
                instancia_para_tabela[alias] = tabela_de(tabela)

    for t in tabelas:
        for campo in t["campos"]:
            if campo["alvoInstancia"]:
                grafo.aresta(t["id"], tabela_de(campo["alvoInstancia"]), "relaciona",
                             detalhe="%s -> %s" % (campo["nome"], campo["alvoCampo"] or "?"))
        for inst in t["instancias"]:
            for rel in inst["relacoes"]:
                if rel["entidade"]:
                    grafo.aresta(t["id"], tabela_de(rel["entidade"]), "relaciona",
                                 detalhe="%s (%s)" % (rel["entidade"], rel["tipo"]))

    # objetos de banco dos dbscripts: ficam sobre a tabela que o script declara; Java os chama pelo nome em texto
    objetos_de_banco = extrair_dbscripts(raiz)
    scripts_de_banco = modulo_java.extrair_scripts_de_banco(raiz) if tipo == "modulo-java" else []
    for objeto in objetos_de_banco:
        grafo.no(objeto)
        if objeto["tabela"]:
            grafo.aresta(objeto["id"], tabela_de(objeto["tabela"]), "sobre")
    chamaveis = {o["nome"]: o["id"] for o in objetos_de_banco + scripts_de_banco
                 if o["tipoObjeto"] not in TIPOS_DE_OBJETO_SEM_CHAMADA}

    # .sql em resources/ e scripts de Objetos de Banco: as tabelas que o SQL toca saem das palavras dele; o Java chama
    # o .sql pelo caminho e a procedure ou view pelo nome
    sql_de_recursos = extrair_sql_de_recursos(raiz)
    for sql in sql_de_recursos + scripts_de_banco:
        palavras = sql.pop("_palavras")
        sql["tabelas"] = sorted({instancia_para_tabela[p] if p in instancia_para_tabela else tabela_de(p)
                                 for p in palavras if p in instancia_para_tabela or eh_tabela_nativa_em_sql(p)})
        grafo.no(sql)
        if sql["tabela"]:
            grafo.aresta(sql["id"], tabela_de(sql["tabela"]), "sobre")
        for tabela in sql["tabelas"]:
            grafo.aresta(sql["id"], tabela, "toca")
    for sql in sql_de_recursos:                # procedure, view ou function criada por um .sql de resources: chamada pelo nome
        for criado in sql["cria"]:
            if criado["tipo"] not in TIPOS_DE_OBJETO_SEM_CHAMADA:
                chamaveis[criado["nome"]] = sql["id"]
    objetos_de_banco = objetos_de_banco + sql_de_recursos + scripts_de_banco
    tabelas_criadas_por_script = {o["nome"] for o in objetos_de_banco if o["tipoObjeto"] == "TABLE"} | {
        c["nome"] for o in objetos_de_banco for c in o.get("cria", []) if c["tipo"] == "TABLE"}

    # dashboards e relatórios: inventário (nome, arquivo, formato); as tabelas vêm das consultas, como nos .sql
    inventariados = inventario.extrair_dashboards(raiz) + inventario.extrair_relatorios(raiz, tipo)
    for item in inventariados:
        citadas = inventario.tabelas_citadas(item.pop("_texto"))
        item["tabelas"] = sorted({instancia_para_tabela[p] if p in instancia_para_tabela else tabela_de(p)
                                  for p in citadas if p in instancia_para_tabela or eh_tabela_nativa_em_sql(p)})
        grafo.no(item)
        for tabela in item["tabelas"]:
            grafo.aresta(item["id"], tabela, "toca")

    def sql_citados(literais):
        """Ids dos .sql de resources cujo caminho (ou nome do arquivo) aparece em algum texto literal."""
        achados = []
        for lit in literais:
            if not lit.lower().endswith(".sql"):
                continue
            caminho = re.sub(r"^classpath:", "", lit.replace("\\", "/")).lstrip("/")
            exatos = [s["id"] for s in sql_de_recursos if s["id"][7:] == caminho or s["id"][7:].endswith("/" + caminho)]
            achados += exatos or [s["id"] for s in sql_de_recursos if s["nome"] == os.path.basename(caminho)]
        return list(dict.fromkeys(achados))

    def objetos_citados(literais):
        """Ids dos objetos de banco que o código chama: nome de procedure/view em texto literal, ou caminho de .sql."""
        por_nome = [id_ for nome, id_ in chamaveis.items()
                    if any(re.search(r"\b%s\b" % re.escape(nome), t, re.I) for t in literais)]
        return por_nome + sql_citados(literais)

    # classes conhecidas e grupos
    prefixo = _prefixo_comum([c["pacote"] for c in classes])
    nomes_de_classe = {}
    for c in classes:
        c["grupo"] = _grupo(c["pacote"], prefixo)
        if tipo == "modulo-java":
            c["grupo"] = modulo_java.grupo_do_pacote(c["pacote"], c["grupo"])
        nomes_de_classe.setdefault(c["nome"], []).append(c["id"])

    servicos = {}
    for c in classes:
        for a in c["anotacoes"]:
            if a["tipo"] in ("controller", "service") and a.get("serviceName"):
                sid = "servico:" + a["serviceName"]
                servicos[a["serviceName"]] = {"id": sid, "nome": a["serviceName"], "classe": c["id"],
                                              "camada": "backend", "metodos": c["metodos"]}
                grafo.no(servicos[a["serviceName"]])

    # constantes de texto por classe (EntidadesModelCode.PRODUTO = "Produto"): quem as usa acessa a tabela
    constantes = {}
    for c in classes:
        achadas = dict(RE_CONSTANTE.findall(c["_fonte"]))
        if achadas:
            constantes[c["nome"]] = achadas

    def literais_de(trecho, fonte, nome_da_classe):
        """Textos do trecho que podem nomear tabela: literais, constantes de outras classes e import static."""
        literais = set(RE_LITERAL.findall(trecho))
        corpo = re.sub(r"^\s*import\s.*$", "", trecho, flags=re.M)
        for dono, nome_constante in RE_REFERENCIA_ESTATICA.findall(corpo):
            if nome_constante in constantes.get(dono, {}) and dono != nome_da_classe:
                literais.add(constantes[dono][nome_constante])
        for dono, nome_constante in RE_IMPORT_ESTATICO.findall(fonte):      # import static ...Dono.NOME ou .*
            if dono not in constantes or dono == nome_da_classe:
                continue
            nomes = constantes[dono] if nome_constante == "*" else {nome_constante: constantes[dono].get(nome_constante)}
            for nome_c, valor in nomes.items():
                if valor is not None and re.search(r"\b%s\b" % re.escape(nome_c), corpo):
                    literais.add(valor)
        if trecho is not fonte:                                            # método: constante da própria classe que ele usa
            for nome_c, valor in constantes.get(nome_da_classe, {}).items():
                if re.search(r"\b%s\b" % re.escape(nome_c), corpo):
                    literais.add(valor)
        for argumento in RE_PARAMETRO_DO_SISTEMA.findall(trecho):         # TSIPAR lido pela plataforma: nome de parâmetro
            parametro = argumento.strip('"') if argumento.startswith('"') else constantes.get(nome_da_classe, {}).get(argumento)
            literais.discard(parametro)
        return literais

    def campo_de(nome):
        """Id do campo adicional citado no código: o da entidade que o define, ou um nó sem entidade (provável)."""
        ids = campos_por_nome.get(nome, [])
        if len(ids) == 1:
            return ids[0]
        id_ = "campo:" + nome
        grafo.no({"id": id_, "nome": nome, "entidade": "", "descricao": "", "tipoDado": "", "tamanho": "",
                  "obrigatorio": False, "camada": "banco", "tipo": "campo", "origem": "codigo", "arquivo": ""})
        return id_

    def acessos_de(literais):
        """(id da tabela, literal, certeza) para cada literal que é instância/tabela do dicionário ou tabela nativa."""
        acessos = []
        for lit in sorted(literais):
            if lit in instancia_para_tabela:
                acessos.append((instancia_para_tabela[lit], lit, None))
            elif lit.startswith("AD_") and lit not in tabelas_criadas_por_script and RE_TABELA_NATIVA.match(lit):
                acessos.append((campo_de(lit), lit, "provavel"))          # AD_ que o projeto não define como tabela é campo
            elif RE_TABELA_NATIVA.match(lit):
                acessos.append((tabela_de(lit), lit, "provavel"))
        return acessos

    conhecidos = set(nomes_de_classe)
    herdeiros = {}                       # nome simples do tipo -> ids das classes que o estendem ou implementam
    for c in classes:
        for super_tipo in fluxo.supertipos(fluxo.mascarar(c["_fonte"])):
            if super_tipo in conhecidos:
                herdeiros.setdefault(super_tipo, []).append(c["id"])

    def fluxo_da_classe(c, fonte):
        """Por método: a quem chama, que tabelas toca e que mensagens pode lançar."""
        mascara = fluxo.mascarar(fonte)
        corpos = fluxo.corpos_dos_metodos(fonte, mascara, c["nome"])
        variaveis = fluxo.tipos_declarados(mascara, conhecidos)
        textos = dict(_constantes_de_texto(fonte), **{k: str(v) for k, v in c["limites"].items()})
        resultado = {}
        for metodo, (original, mascarado) in corpos.items():
            alvos = []
            for tipo, chamado in sorted(fluxo.chamadas(mascarado, c["nome"], variaveis, set(corpos), conhecidos)):
                for destino in nomes_de_classe[tipo] + herdeiros.get(tipo, []):
                    alvos.append("%s#%s" % (destino, chamado))
            literais = literais_de(original, fonte, c["nome"])
            info = {"chama": alvos,
                    "tabelas": [{"id": t, "detalhe": lit, "certeza": certeza} if certeza else {"id": t, "detalhe": lit}
                                for t, lit, certeza in acessos_de(literais)],
                    "objetos": objetos_citados(literais),
                    "mensagens": _mensagens(original, textos)}
            resultado[metodo] = {k: v for k, v in info.items() if v}
        return resultado

    for c in classes:
        fonte = c.pop("_fonte")
        grafo.no(c)
        c["fluxo"] = fluxo_da_classe(c, fonte)
        # dependências entre classes (nome simples, com ou sem import)
        for ref in sorted(set(RE_CLASSE.findall(fonte))):
            for alvo in nomes_de_classe.get(ref, []):
                grafo.aresta(c["id"], alvo, "usa")
        # acesso a tabelas por literal (instância, tabela ou tabela nativa), direto ou por constante
        literais_da_classe = literais_de(fonte, fonte, c["nome"])
        for id_objeto in objetos_citados(literais_da_classe):
            grafo.aresta(c["id"], id_objeto, "executa")
        for tabela, lit, certeza in acessos_de(literais_da_classe):
            grafo.aresta(c["id"], tabela, "acessa", detalhe=lit, **({"certeza": certeza} if certeza else {}))
        if tipo == "modulo-java" and c.get("botao") and c.get("entidade"):
            grafo.aresta(c["id"], tabela_de(c["entidade"]), "observa", detalhe=c["entidade"])
            if "cadastro:" + c["entidade"] in {m["id"] for m in menu}:
                grafo.aresta("cadastro:" + c["entidade"], c["id"], "aciona")
        for a in c["anotacoes"]:
            if a["tipo"] == "listener":
                for inst in a.get("instanceNames", []):
                    grafo.aresta(c["id"], tabela_de(inst), "observa", detalhe=inst)
            if a.get("serviceName"):
                grafo.aresta("servico:" + a["serviceName"], c["id"], "implementado por")

    # telas: menu mais html5; chamadas a serviços conhecidos (nome do serviço e método como literais)
    for item in menu:
        grafo.no(item)
        if item["tipo"] == "cadastro" and item["instancia"]:
            grafo.aresta(item["id"], tabela_de(item["instancia"]), "mostra")
    for nome, tela in telas.items():
        texto = tela.pop("_texto")
        existente = grafo.nos.get(tela["id"])
        if existente:
            existente["arquivos"] = tela["arquivos"]
        else:
            tela["nome"] = nome
            tela["descricao"] = ""
            tela["tipo"] = "tela"
            grafo.no(tela)
        for nome_servico, servico in servicos.items():
            if nome_servico not in texto:
                continue
            chamados = [m for m in servico["metodos"] if re.search(r"""['"]%s['"]""" % re.escape(m), texto)]
            if chamados:
                for m in chamados:
                    grafo.aresta(tela["id"], servico["id"], "chama", detalhe=m)
            else:
                grafo.aresta(tela["id"], servico["id"], "chama")

    objetos = [n for n in grafo.nos.values() if n["id"].startswith("classe:")]
    return {
        "meta": {"extrator": VERSAO_EXTRATOR, "geradoEm": datetime.now().strftime("%d/%m/%Y %H:%M"),
                 "projeto": os.path.basename(os.path.abspath(raiz)), "prefixoDePacote": prefixo,
                 "tipoDeProjeto": tipo},
        "nos": list(grafo.nos.values()),
        "arestas": grafo.arestas,
        "estatisticas": {
            "tabelas": sum(1 for n in grafo.nos.values() if n["id"].startswith("tabela:") and n.get("tipo") != "externa"),
            "telas": sum(1 for n in grafo.nos.values() if n["id"].startswith("tela:")),
            "cadastros": sum(1 for n in grafo.nos.values() if n["id"].startswith("cadastro:")),
            "servicos": len(servicos), "classes": len(objetos), "arestas": len(grafo.arestas),
            "objetosDeBanco": len(objetos_de_banco),
            "dashboards": sum(1 for n in grafo.nos.values() if n["id"].startswith("dashboard:")),
            "relatorios": sum(1 for n in grafo.nos.values() if n["id"].startswith("relatorio:")),
            "camposAdicionais": sum(1 for n in grafo.nos.values() if n["id"].startswith("campo:")),
        },
    }


MARCADORES_DO_MODULO_JAVA = re.compile(
    r"\b(?:implements|extends)\s+[^{;]*\b(?:AcaoRotinaJava|EventoProgramavelJava|RegraNegocioJava|ScheduledAction|Regra)\b")
LIMITE_DE_ARQUIVOS_PARA_DETECTAR = 600
MENSAGEM_DE_TIPO_NAO_COBERTO = {
    "desconhecido": "Tipo de projeto não reconhecido (sem datadictionary/, dbscripts/ nem classes de Módulo Java): "
                    "confirmar com o usuário se é Addon Studio ou Módulo Java.",
}
CODIGO_DE_SAIDA_DO_TIPO = {"desconhecido": 3}


def detectar_tipo(raiz):
    """'addon' (datadictionary/ ou dbscripts/ na raiz), 'modulo-java' (Telas Adicionais/ ou classe que implementa
    AcaoRotinaJava, EventoProgramavelJava, RegraNegocioJava, Regra ou ScheduledAction) ou 'desconhecido'."""
    if any(os.path.isdir(os.path.join(raiz, d)) for d in ("datadictionary", "dbscripts")):
        return "addon"
    if os.path.isdir(os.path.join(raiz, "Telas Adicionais")):
        return "modulo-java"
    for caminho in arquivos(raiz, lambda c: c.endswith(".java"))[:LIMITE_DE_ARQUIVOS_PARA_DETECTAR]:
        if MARCADORES_DO_MODULO_JAVA.search(ler(caminho)):
            return "modulo-java"
    return "desconhecido"


def main(argv):
    if len(argv) < 2:
        sys.exit("uso: python extrair.py <raiz do projeto> <saida.json>")
    tipo = detectar_tipo(argv[0])
    if tipo in MENSAGEM_DE_TIPO_NAO_COBERTO:
        print(MENSAGEM_DE_TIPO_NAO_COBERTO[tipo], file=sys.stderr)
        sys.exit(CODIGO_DE_SAIDA_DO_TIPO[tipo])
    mapa = montar(argv[0], tipo)
    with open(argv[1], "w", encoding="utf-8") as f:
        json.dump(mapa, f, ensure_ascii=False, indent=1)
    print(json.dumps(mapa["estatisticas"]))


if __name__ == "__main__":
    main(sys.argv[1:])
