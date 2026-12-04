"""Leitura de projeto Módulo Java Sankhya (JAR importado à mão, sem Addon Studio).

O que muda em relação ao Addon: não há `datadictionary/`, `menu.xml` nem anotações. As tabelas, as telas e o registro de
botões e eventos vêm do `metadata.xml` do Construtor de Telas (dentro de `Metadados_*.zip`, em `Telas Adicionais/`); os
artefatos Java se reconhecem pela interface que implementam (`AcaoRotinaJava`, `EventoProgramavelJava`,
`ScheduledAction`, `RegraNegocioJava`, `Regra`); os scripts de banco ficam em `Objetos de Banco/`. Os `.sql` de
`Java/resources` são lidos pelo extrator comum. Ver references/modulo-java.md.
"""

import os
import re
import zipfile
import xml.etree.ElementTree as ET

import fluxo
from leitura import analisar_sql, arquivos, criacoes_de_objeto, ler, relativo

LIMITE_DO_XML_EM_BYTES = 30 * 1024 * 1024
PREFIXO_DE_TABELA_ADICIONAL = "AD_"
PASTAS_DE_CAMADA = {"actionbutton", "component", "controller", "enums", "exception", "event", "dto", "job", "regra",
                    "repository", "service", "helper", "utils"}
INTERFACES_DO_MODULO = {
    "AcaoRotinaJava": ("actionbutton", "Botão de ação"),
    "EventoProgramavelJava": ("listener", "Evento programável"),
    "ScheduledAction": ("job", "Ação agendada"),
    "RegraNegocioJava": ("businessrule", "Regra de negócio"),
    "Regra": ("businessrule", "Regra de negócio"),
}
METODOS_DE_EVENTO = ("beforeInsert", "beforeUpdate", "beforeDelete", "afterInsert", "afterUpdate", "afterDelete",
                     "beforeCommit")
RE_IMPLEMENTA = re.compile(r"\bclass\s+\w+[^{]*?\bimplements\s+([^{]+)\{")
RE_ENTIDADE_NO_JAVADOC = re.compile(r"Entidade\s*:\s*([A-Za-z_]\w*)(?:\s*\(\s*(?:tela|tabela)\s+([A-Z][A-Z0-9_]{2,})\s*\))?")
RE_CONSTANTE_COM_JAVADOC = re.compile(
    r"/\*\*((?:(?!\*/).)*)\*/\s*(?:public\s+)?static\s+final\s+String\s+\w+\s*=\s*\"([^\"]+)\"", re.S)
RE_TABELA_NO_JAVADOC = re.compile(r"(?i:tabela|inst[aâ]ncia\s+de|table)\s+([A-Z][A-Z0-9_]{2,})")
RE_BLOCO_DE_CONFIGURACAO = re.compile(r"Configura[cç][aã]o\s+no\s+Sankhya\s*:(.*?)(?:\*/|\Z)", re.S | re.I)
RE_LINHA_DE_CONFIGURACAO = re.compile(r"^\s*\*?\s*-?\s*([A-Za-zÀ-ú][A-Za-zÀ-ú ]*?)\s*:\s*(.*?)\s*$")
RE_PARAMETRO_DO_BOTAO = re.compile(r"^\s*\*?\s*(\w+)\s*--\s*(.*?)\s*$")
RE_SOBRE_TABELA = re.compile(r"\bON\s+([\w$.\"]+)", re.I)


def _texto(el, tag):
    achado = el.find(tag)
    return (achado.text or "").strip() if achado is not None else ""


def _metadados_em(raiz):
    """(origem, bytes) de cada `metadata.xml`: solto, ou dentro de um zip `Metadados_*.zip` ou de `Telas Adicionais/`.
    Só o XML é lido do zip: o JAR que vai junto não é aberto."""
    achados = []
    for caminho in arquivos(raiz, lambda c: c.lower().endswith((".zip", ".xml"))):
        origem = relativo(raiz, caminho)
        if caminho.lower().endswith(".xml"):
            if os.path.basename(caminho).lower() == "metadata.xml":
                with open(caminho, "rb") as f:
                    achados.append((origem, f.read()))
            continue
        if "metadados" not in os.path.basename(caminho).lower() and "telas adicionais" not in origem.lower():
            continue
        try:
            pacote = zipfile.ZipFile(caminho)
        except zipfile.BadZipFile:
            continue
        for info in pacote.infolist():
            if info.filename.lower().endswith("metadata.xml") and info.file_size <= LIMITE_DO_XML_EM_BYTES:
                achados.append((origem + "!" + info.filename, pacote.read(info)))
    return achados


def _campos(instancia):
    campos = []
    for c in instancia.findall("./fields/field"):
        propriedades = {p.get("name", ""): (p.text or "").strip() for p in c.findall("./properties/prop")}
        campos.append({
            "nome": c.get("name", ""), "descricao": _texto(c, "description"),
            "tipoDado": c.get("dataType", ""), "tamanho": c.get("size", ""),
            "obrigatorio": c.get("allowNull") == "N", "somenteLeitura": propriedades.get("readOnly") == "S",
            "aba": propriedades.get("UITabName", ""), "grupo": propriedades.get("UIGroupName", ""),
            "alvoInstancia": "", "alvoCampo": "",
        })
    return campos


def _relacoes(instancia, aliases):
    relacoes = []
    for r in instancia.findall("./relationShip/relation"):
        entidade = r.get("entityName", "")
        destino = r.find("targetInfo")
        if destino is not None and destino.get("tableName") and entidade:
            aliases.setdefault(entidade, destino.get("tableName"))
        relacoes.append({"entidade": entidade, "tipo": r.get("type", ""),
                         "campos": [{"local": f.get("localName", ""), "alvo": f.get("targetName", "")}
                                    for f in r.findall("./fields/field")]})
    return relacoes


def _registros(instancia, tag, tipo):
    saida = []
    for el in instancia.findall("./%ss/%s" % (tag, tag)):
        chamada = el.find("./%sConfig/javaCall" % tag)
        if chamada is None or not chamada.get("className"):
            continue
        saida.append({"tipo": tipo, "classe": chamada.get("className"), "entidade": chamada.get("entityName", ""),
                      "descricao": _texto(el, "description"), "modulo": _texto(el, "moduleName")})
    return saida


def extrair_metadados(raiz):
    """{tabelas, cadastros, registros, aliases} dos `metadata.xml` do Construtor de Telas.

    tabelas: mesmo formato do dicionário do Addon. cadastros: um por instância (a tela nasce dela, `category` é a pasta
    do menu). registros: botões (`acao`) e eventos (`evento`) com a classe, a entidade e o texto cadastrado.
    aliases: nome de instância citado numa relação -> tabela real (Produto -> TGFPRO)."""
    tabelas, cadastros, registros, aliases = {}, {}, [], {}
    for origem, dados in _metadados_em(raiz):
        try:
            xml = ET.fromstring(dados)
        except ET.ParseError:
            continue
        for inst in xml.iter("instance"):
            nome = inst.get("name", "")
            info = inst.find("tableInfo")
            tabela = (info.get("name") if info is not None else "") or nome
            descricao_da_instancia = _texto(inst, "instanceDescription")
            existente = tabelas.get(tabela)
            if existente is None:
                nativa = not tabela.upper().startswith(PREFIXO_DE_TABELA_ADICIONAL)   # Módulo Java: tabela adicional leva AD_
                tabelas[tabela] = {
                    "id": "tabela:" + tabela, "nome": tabela, "tipo": "nativa" if nativa else "tabela", "camada": "banco",
                    "arquivo": origem,
                    "descricao": (_texto(info, "tableDescription") if info is not None else "") or descricao_da_instancia,
                    "chave": [k.tag for k in info.findall("./primaryKey/*")] if info is not None else [],
                    "instancias": [{"nome": nome, "descricao": descricao_da_instancia, "nativa": nativa,
                                    "relacoes": _relacoes(inst, aliases)}],
                    "campos": _campos(inst)}
            else:                                      # isUpdate="true" acrescenta campos e relações à instância existente
                conhecidos = {c["nome"] for c in existente["campos"]}
                existente["campos"] += [c for c in _campos(inst) if c["nome"] not in conhecidos]
                existente["instancias"][0]["relacoes"] += _relacoes(inst, aliases)
            cadastros.setdefault(nome, {
                "id": "cadastro:" + nome, "menuId": nome, "tipo": "cadastro", "camada": "front",
                "descricao": descricao_da_instancia, "pasta": _texto(info, "category") if info is not None else "",
                "url": "", "instancia": nome, "observacao": _texto(info, "telaDescription") if info is not None else ""})
            registros += _registros(inst, "action", "acao") + _registros(inst, "event", "evento")
    return {"tabelas": list(tabelas.values()), "cadastros": list(cadastros.values()), "registros": registros,
            "aliases": aliases}


def aliases_das_entidades_java(fontes):
    """Constantes de nome de entidade com Javadoc que cita a tabela ("Instancia de TGFDTP", "tabela AD_X"):
    valor da constante -> tabela. Serve para ligar `PrevisaoEntrega` a `TGFDTP`."""
    aliases = {}
    for fonte in fontes:
        for m in RE_CONSTANTE_COM_JAVADOC.finditer(fonte):
            tabela = RE_TABELA_NO_JAVADOC.search(m.group(1))
            if tabela and tabela.group(1) != m.group(2):
                aliases.setdefault(m.group(2), tabela.group(1))
    return aliases


def grupo_do_pacote(pacote, grupo_padrao):
    """A demanda é o segmento antes da pasta da camada (`...atualizardtentrega.actionbutton` -> atualizardtentrega)."""
    partes = pacote.split(".")
    for i, parte in enumerate(partes):
        if parte in PASTAS_DE_CAMADA and i > 0:
            return partes[i - 1]
    return grupo_padrao


def _sem_acento(texto):
    return texto.translate(str.maketrans("áàâãäéèêëíìîïóòôõöúùûüçÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ", "aaaaaeeeeiiiiooooouuuucAAAAAEEEEIIIIOOOOOUUUUC")).lower()


def configuracao_no_sankhya(fonte):
    """Bloco "Configuracao no Sankhya" do Javadoc da classe: onde o artefato está configurado (Entidade, Tipo, Classe,
    Descricao sugerida) e os parametros do botao. Vazio se a classe não tem o bloco."""
    achado = RE_BLOCO_DE_CONFIGURACAO.search(fonte)
    if not achado:
        return {}
    configuracao, parametros = {}, []
    for linha in achado.group(1).splitlines():
        parametro = RE_PARAMETRO_DO_BOTAO.match(linha)
        if parametro:
            parametros.append({"nome": parametro.group(1), "texto": parametro.group(2).strip('"')})
            continue
        item = RE_LINHA_DE_CONFIGURACAO.match(linha)
        if item and item.group(2):
            configuracao.setdefault(_sem_acento(item.group(1)).split("(")[0].strip(), item.group(2).strip().strip('"'))
    saida = {}
    if configuracao.get("entidade"):
        saida["entidadeTexto"] = configuracao["entidade"]
    for chave, destino in (("tipo", "tipo"), ("classe", "classe"), ("classe java", "classe"), ("descricao sugerida", "descricaoSugerida")):
        if configuracao.get(chave):
            saida.setdefault(destino, configuracao[chave])
    if parametros:
        saida["parametros"] = parametros
    return saida


def classificar(fonte, mascara, nome, fqn, registros_por_classe, frase_da_classe):
    """(anotações equivalentes, extras do nó) de uma classe pela interface que ela implementa."""
    implementa = RE_IMPLEMENTA.search(mascara)
    if not implementa:
        return [], {}
    interfaces = [re.sub(r"<.*", "", t).split(".")[-1].strip() for t in re.split(r",(?![^<]*>)", implementa.group(1))]
    reconhecidas = [i for i in interfaces if i in INTERFACES_DO_MODULO]
    if not reconhecidas:
        return [], {}
    registro = registros_por_classe.get(fqn)
    configuracao = configuracao_no_sankhya(fonte)
    entidade = registro["entidade"] if registro else ""
    tabela_da_entidade = ""
    if not entidade:
        achada = RE_ENTIDADE_NO_JAVADOC.search(fonte)
        entidade, tabela_da_entidade = (achada.group(1), achada.group(2) or "") if achada else ("", "")
    corpos = fluxo.corpos_dos_metodos(fonte, mascara, nome)
    eventos = [m for m in METODOS_DE_EVENTO if m in corpos and corpos[m][1].strip()]
    anotacoes = []
    for interface in reconhecidas:
        tipo, rotulo = INTERFACES_DO_MODULO[interface]
        item = {"tipo": tipo, "texto": "", "origem": "interface", "rotulo": rotulo}
        if tipo == "listener":
            item["rotulo"] = rotulo + (": " + ", ".join(eventos) if eventos else "")
            item["instanceNames"] = [entidade] if entidade else []
        anotacoes.append(item)
    extras = {"entidade": entidade, "eventosImplementados": eventos}
    if tabela_da_entidade and tabela_da_entidade != entidade:
        extras["tabelaDaEntidade"] = tabela_da_entidade
    if configuracao:
        extras["configuracao"] = configuracao
    # texto do botão: o cadastrado no Sankhya, senão a "Descricao sugerida" do Javadoc, senão a primeira frase dele
    descricao = registro["descricao"] if registro else ""
    if any(a["tipo"] == "actionbutton" for a in anotacoes):
        extras["botao"] = True
        descricao = descricao or configuracao.get("descricaoSugerida", "") or frase_da_classe(fonte)
    if registro:
        extras["registrado"] = True
        extras["registro"] = {"modulo": registro["modulo"], "tipo": registro["tipo"]}
    if descricao:
        extras["descricao"] = descricao
    return anotacoes, extras


def extrair_scripts_de_banco(raiz):
    """Objetos criados pelos `.sql` de `Objetos de Banco/`: um nó por CREATE (procedure, function, trigger, view...).
    `_palavras` serve ao montar() para achar as tabelas; arquivo sem CREATE vira um nó de tipo SCRIPT."""
    nos = []
    for caminho in arquivos(raiz, lambda c: c.lower().endswith(".sql") and "objetos de banco" in c.lower().replace(os.sep, "/")):
        texto = ler(caminho)
        descricao, operacoes, palavras, limpo = analisar_sql(texto)
        arquivo = relativo(raiz, caminho)
        criados = criacoes_de_objeto(limpo) or [("SCRIPT", os.path.splitext(os.path.basename(caminho))[0].upper(), 0)]
        for tipo, nome, fim in criados:
            sobre = RE_SOBRE_TABELA.search(limpo, fim) if tipo in ("TRIGGER", "INDEX") else None
            nos.append({"id": "objeto:" + nome, "nome": nome, "tipoObjeto": tipo, "origem": "script",
                        "tabela": sobre.group(1).strip('"').split(".")[-1].upper() if sobre else "",
                        "descricao": descricao, "camada": "banco", "dialetos": [], "executar": "", "operacoes": operacoes,
                        "tabelas": [], "linhas": texto.count("\n") + 1,
                        "scripts": [{"arquivo": arquivo, "ordem": "", "titulo": ""}],
                        "_palavras": [p for p in palavras if p != nome]})
    return nos
