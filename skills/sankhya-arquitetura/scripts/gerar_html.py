"""Gera o HTML explorável da arquitetura: processo, tabelas, telas, objetos e regras.

Uso: python gerar_html.py <mapa.json> <processo.json> <saida.html>

mapa.json    gerado pelo extrair.py (fatos extraídos do código)
processo.json  o processo de negócio da rotina, escrito e revisado por uma pessoa
               (ver references/processo.md). Cada passo ancora no mapa: tela:, cadastro:,
               servico:Nome#metodo, classe:Nome e tabela:Nome. Âncora que não existe no
               mapa é erro: o processo nunca cita o que o código não tem.

O HTML sai em arquivo único, offline, na identidade do documento de entrega (navy e verde,
barra lateral), com o processo em raias, painel técnico por passo e busca inversa ("onde é usado?").
"""

import json
from collections import Counter, deque
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _brand as B

AQUI = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(AQUI, os.pardir, "assets", "visualizador.html")
ORDEM_CAMADAS = ("front", "backend", "banco")
RAIAS_PADRAO = [{"id": "usuario", "label": "Usuário"}, {"id": "sistema", "label": "Sistema"},
                {"id": "dados", "label": "Resultado"}]
CAMADA_DA_RAIA = {"usuario": "front", "sistema": "backend", "dados": "banco"}
CAMADA_DO_TIPO = {"tela": "front", "cadastro": "front", "servico": "backend", "classe": "backend",
                  "tabela": "banco", "objeto": "banco", "dashboard": "front", "relatorio": "front", "campo": "banco"}
ROTULO_DA_BUSCA = {"tela": "tela", "cadastro": "cadastro", "servico": "serviço", "classe": "classe", "tabela": "tabela",
                   "objeto": "objeto de banco", "dashboard": "dashboard", "relatorio": "relatório", "campo": "campo adicional"}
RE_LIMITE_NO_TEXTO = re.compile(r"\{\{(\w+)\.(\w+)(?:\|(mb))?\}\}")
BYTES_POR_MB = 1024 * 1024
LIMITE_DEPENDENCIAS = 12
LIMITE_MENSAGENS = 10
LIMIAR_TRANSVERSAL = 3     # classe que aparece em tantos passos (e em metade deles) é transversal, não dependência do passo
PREFIXO_DE_RASCUNHO = "A escrever"
MENSAGEM_DE_ERRO_DO_PROCESSO = "processo.json cita o que o código não tem:\n- "
DICA_DO_MODO_TOLERANTE = "\n(Para gerar mesmo assim, com os passos afetados marcados no documento: --tolerante.)"
TEXTO_DO_VALOR_AUSENTE = "(valor não encontrado no código)"
RE_PREFIXO_DE_CADASTRO = re.compile(r"^(?:cadastro|tabela|registro|item|itens|linha|linhas)s?\s+(?:de\s+|do\s+|da\s+|das\s+|dos\s+)?", re.I)
PROFUNDIDADE_MAXIMA = 4    # quantas chamadas adiante o rastreio de um passo acompanha


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


class Indice:
    """Procura nós do mapa por id exato, nome simples de classe ou nome de instância."""

    def __init__(self, mapa):
        self.nos = {n["id"]: n for n in mapa["nos"]}
        self.classes_por_nome, self.tabela_por_instancia, self.arestas_de = {}, {}, {}
        for a in mapa["arestas"]:
            self.arestas_de.setdefault(a["de"], []).append(a)
        for n in mapa["nos"]:
            if n["id"].startswith("classe:"):
                self.classes_por_nome.setdefault(n["nome"], []).append(n["id"])
            if n["id"].startswith("tabela:"):
                self.tabela_por_instancia[n["nome"]] = n["id"]
                for inst in n.get("instancias", []):
                    self.tabela_por_instancia.setdefault(inst["nome"], n["id"])

    def resolver(self, ancora):
        """(id, metodo) ou levanta KeyError com o motivo."""
        base, _, metodo = ancora.partition("#")
        if base.startswith("botao:"):
            candidatas = [i for i in self.classes_por_nome.get(base[6:], []) if self.nos[i].get("botao")]
            if len(candidatas) != 1:
                raise KeyError("%s não é um botão de ação do mapa (classe com @ActionButton)" % ancora)
            achado = candidatas[0]
        elif base in self.nos:
            achado = base
        elif base.startswith("classe:") and len(self.classes_por_nome.get(base[7:], [])) == 1:
            achado = self.classes_por_nome[base[7:]][0]
        elif base.startswith("classe:") and len(self.classes_por_nome.get(base[7:], [])) > 1:
            raise KeyError("%s é ambígua (use o nome completo): %s" % (ancora, ", ".join(self.classes_por_nome[base[7:]])))
        elif base.startswith("tabela:") and base[7:] in self.tabela_por_instancia:
            achado = self.tabela_por_instancia[base[7:]]
        else:
            raise KeyError("%s não existe no mapa" % ancora)
        if metodo and metodo not in (self.nos[achado].get("metodos") or []):
            raise KeyError("%s: o método %s não existe no serviço" % (ancora, metodo))
        return achado, metodo


def expandir_limites(valor, indice, erros, substituto=None):
    """Troca {{Classe.CONSTANTE}} (ou {{Classe.CONSTANTE|mb}}) pelo valor lido do código, em todo texto do processo.
    Sem `substituto`, referência que não existe vira erro; com ele (modo tolerante), o texto recebe o substituto."""
    if isinstance(valor, list):
        return [expandir_limites(v, indice, erros, substituto) for v in valor]
    if isinstance(valor, dict):
        return {k: expandir_limites(v, indice, erros, substituto) for k, v in valor.items()}
    if not isinstance(valor, str):
        return valor

    def trocar(m):
        classe, nome, formato = m.groups()
        ids = indice.classes_por_nome.get(classe, [])
        if len(ids) != 1:
            erros.append("%s: classe %s %s" % (m.group(0), classe, "ambígua" if ids else "não existe no mapa"))
            return m.group(0) if substituto is None else substituto
        limites = indice.nos[ids[0]].get("limites", {})
        if nome not in limites:
            erros.append("%s: %s não é constante numérica da classe %s" % (m.group(0), nome, classe))
            return m.group(0) if substituto is None else substituto
        if formato == "mb":
            return ("%g MB" % round(limites[nome] / BYTES_POR_MB, 1)).replace(".", ",")
        return f"{limites[nome]:,}".replace(",", ".")                  # 1.500, como se escreve em português
    return RE_LIMITE_NO_TEXTO.sub(trocar, valor)


def entradas_das_ancoras(indice, ancoras):
    """(classe, método ou None) dos serviços e classes citados; o método vale só para serviço."""
    entradas = []
    for id_, metodo in ancoras:
        if id_.startswith("servico:"):
            entradas.append((indice.nos[id_]["classe"], metodo or None))
        elif id_.startswith("classe:"):
            entradas.append((id_, None))
    return entradas


def rastrear(indice, entradas):
    """O que o passo realmente usa: a partir dos métodos de entrada (todos, se o passo cita só a classe), segue as
    chamadas entre métodos até PROFUNDIDADE_MAXIMA. Devolve (tabelas tocadas, classes alcançadas, mensagens).
    Classe sem fluxo lido (ou método que não achei) recai no que a classe inteira faz."""
    tabelas, alcancadas, mensagens = set(), [], []
    entrada_de_classe = {c for c, _ in entradas}
    visitados, fila = set(), deque()

    def alcancar(classe):
        if classe not in entrada_de_classe and classe not in alcancadas:
            alcancadas.append(classe)

    for classe, metodo in entradas:
        fluxo = indice.nos[classe].get("fluxo") or {}
        for ar in indice.arestas_de.get(classe, []):
            if ar["tipo"] == "observa":                  # listener: a tabela observada é parte do que ele faz
                tabelas.add(ar["para"])
        metodos = [metodo] if metodo in fluxo else ([] if metodo else list(fluxo))
        if not metodos:
            mensagens += indice.nos[classe].get("mensagens", [])
            for ar in indice.arestas_de.get(classe, []):
                if ar["tipo"] == "acessa":
                    tabelas.add(ar["para"])
                elif ar["tipo"] == "usa":
                    alcancar(ar["para"])
        fila.extend((classe, m, 0) for m in metodos)

    while fila:
        classe, metodo, profundidade = fila.popleft()
        if (classe, metodo) in visitados:
            continue
        visitados.add((classe, metodo))
        info = indice.nos[classe]["fluxo"][metodo]
        if info:                                        # getter e construtor vazios (DTO, exceção) não contam como dependência
            alcancar(classe)
        tabelas.update(t["id"] for t in info.get("tabelas", []))
        for objeto in info.get("objetos", []):                  # objeto de banco ou .sql chamado pelo método
            tabelas.add(objeto)
            tabelas.update(indice.nos[objeto].get("tabelas", []))   # e as tabelas que o .sql toca
        mensagens += info.get("mensagens", [])
        for alvo in info.get("chama", []):
            classe_alvo, _, metodo_alvo = alvo.rpartition("#")
            if profundidade < PROFUNDIDADE_MAXIMA and metodo_alvo in (indice.nos[classe_alvo].get("fluxo") or {}):
                fila.append((classe_alvo, metodo_alvo, profundidade + 1))
    return tabelas, alcancadas, list(dict.fromkeys(mensagens))


def separar_transversais(nos):
    """Classes que a maioria dos passos usa (autorização, transação, log) saem de 'Também usa' e vão para 'transversal'."""
    contagem = Counter(c for n in nos for c in set(n["depende"]))
    com_dependencias = sum(1 for n in nos if n["depende"])
    transversais = {c for c, k in contagem.items() if k >= LIMIAR_TRANSVERSAL and k * 2 >= com_dependencias}
    for n in nos:
        n["transversal"] = [c for c in n["depende"] if c in transversais]
        n["depende"] = [c for c in n["depende"] if c not in transversais][:LIMITE_DEPENDENCIAS]


def avisos_do_processo(indice, processo, nos):
    """Conferências que não impedem a geração, mas pedem olho humano: rascunho esquecido e entidade com cadastro próprio gravada sem citação."""
    avisos = []
    for n in nos:
        if str(n.get("descricao", "")).startswith(PREFIXO_DE_RASCUNHO):
            avisos.append("passo %s (%s) ainda é rascunho: reescrever título e descrição" % (n["id"], n.get("titulo", "")))
    texto = ("%s %s" % (processo.get("titulo", ""), processo.get("descricao", ""))).lower()
    com_cadastro = {ar["para"] for arestas in indice.arestas_de.values() for ar in arestas if ar["tipo"] == "mostra"}
    for n in nos:
        if n.get("raia") != "dados":
            continue
        for a in n["ancoras"]:
            tabela = indice.nos[a["id"]]
            # só entidade com cadastro próprio no menu: staging, lote e tabela de apoio não precisam estar no título
            if a["id"] not in com_cadastro or tabela.get("tipo") == "externa" or not tabela.get("descricao"):
                continue
            nome = RE_PREFIXO_DE_CADASTRO.sub("", tabela["descricao"]).strip().lower()
            if nome and nome not in texto:
                avisos.append('título e descrição do processo não citam "%s" (%s, gravada no passo %s)'
                              % (nome, tabela["nome"], n["id"]))
    return list(dict.fromkeys(avisos))


def grupo_da_rotina(indice, nos):
    """Pacote (grupo) mais citado pelas classes que os passos ancoram: o pacote da rotina."""
    grupos = Counter(indice.nos[c].get("grupo", "") for n in nos
                     for c, _ in entradas_das_ancoras(indice, [(a["id"], a["metodo"]) for a in n["ancoras"]]))
    return grupos.most_common(1)[0][0] if grupos else ""


def derivar_escopo(indice, nos, incluir, erros):
    """Ids do que pertence à rotina: o que os passos alcançam, mais o que `escopo.incluir` pedir (a tela citada traz os
    serviços que chama e o que eles tocam). Tabela de outro dono entra só se a rotina a toca."""
    ids, pontos = set(), []
    for n in nos:
        ids |= set(n["alcance"])
    for a in incluir:
        try:
            id_, metodo = indice.resolver(a)
        except KeyError as e:
            erros.append("escopo.incluir: %s" % e.args[0])
            continue
        ids.add(id_)
        pontos.append((id_, metodo))
    entradas = entradas_das_ancoras(indice, pontos)
    for tela in [i for i in ids if i.startswith(("tela:", "cadastro:"))]:
        for ar in indice.arestas_de.get(tela, []):
            if ar["tipo"] == "chama":
                ids.add(ar["para"])
                entradas.append((indice.nos[ar["para"]]["classe"], ar.get("detalhe") or None))
            elif ar["tipo"] == "mostra":
                ids.add(ar["para"])
    tocadas, classes, _ = rastrear(indice, entradas)
    ids |= tocadas | set(classes) | {c for c, _ in entradas}
    tabelas = {i for i in ids if i.startswith("tabela:")}
    proprias = {t for t in tabelas if indice.nos[t].get("tipo") in ("tabela", "view")}      # do dicionário do addon
    for origem, arestas in indice.arestas_de.items():
        for ar in arestas:
            if ar["tipo"] == "observa" and ar["para"] in tabelas:
                ids.add(origem)                                   # listener, de qualquer pacote, que reage a tabela da rotina
            elif ar["tipo"] == "mostra" and ar["para"] in tabelas:
                ids.add(origem)                                   # cadastro que mostra a tabela da rotina
            elif ar["tipo"] == "sobre" and ar["para"] in proprias:
                ids.add(origem)                                   # índice, view ou carga de dbscripts sobre tabela própria
            elif ar["tipo"] == "relaciona" and origem in proprias and indice.nos[ar["para"]].get("tipo") in ("externa", "nativa"):
                ids.add(ar["para"])
            elif ar["tipo"] == "toca" and ar["para"] in proprias and origem.startswith(("dashboard:", "relatorio:")):
                ids.add(origem)                                   # dashboard ou relatório que lê tabela própria da rotina
    for id_, no in indice.nos.items():
        if id_.startswith("campo:") and no.get("entidade") and "tabela:" + no["entidade"] in ids:
            ids.add(id_)                                          # campo adicional de tabela nativa que a rotina usa
    return ids


def filtrar_e_marcar(mapa, ids, grupo):
    """Mapa só com o escopo. Marca o que é de outro pacote (classe) ou também tocado por outro pacote (tabela)."""
    grupos_da_tabela = {}
    for ar in mapa["arestas"]:
        if ar["tipo"] in ("acessa", "observa") and ar["de"].startswith("classe:"):
            dono = next((n for n in mapa["nos"] if n["id"] == ar["de"]), {}).get("grupo", "")
            grupos_da_tabela.setdefault(ar["para"], set()).add(dono)
    nos = []
    for n in mapa["nos"]:
        if n["id"] not in ids:
            continue
        if n["id"].startswith("classe:") and grupo and n.get("grupo") not in ("", grupo):
            n = dict(n, compartilhado=[n["grupo"]])
        elif n["id"].startswith("tabela:"):
            outros = sorted(g for g in grupos_da_tabela.get(n["id"], set()) if g and g != grupo)
            if outros:
                n = dict(n, compartilhado=outros)
        nos.append(n)
    arestas = [a for a in mapa["arestas"] if a["de"] in ids and a["para"] in ids]
    estatisticas = {"tabelas": sum(1 for n in nos if n["id"].startswith("tabela:") and n.get("tipo") != "externa"),
                    "telas": sum(1 for n in nos if n["id"].startswith("tela:")),
                    "cadastros": sum(1 for n in nos if n["id"].startswith("cadastro:")),
                    "servicos": sum(1 for n in nos if n["id"].startswith("servico:")),
                    "classes": sum(1 for n in nos if n["id"].startswith("classe:")), "arestas": len(arestas),
                    "objetosDeBanco": sum(1 for n in nos if n["id"].startswith("objeto:")),
                    "dashboards": sum(1 for n in nos if n["id"].startswith("dashboard:")),
                    "relatorios": sum(1 for n in nos if n["id"].startswith("relatorio:")),
                    "camposAdicionais": sum(1 for n in nos if n["id"].startswith("campo:"))}
    meta = dict(mapa["meta"], escopo={"classes": estatisticas["classes"], "totalClasses": mapa["estatisticas"]["classes"]})
    return dict(mapa, nos=nos, arestas=arestas, estatisticas=estatisticas, meta=meta)


def resolver_processo(mapa, processo, tolerante=False):
    """Processo com âncoras resolvidas e campos derivados. Âncora que não existe no código é erro; no modo
    tolerante vira aviso, o passo guarda a lista em `ausentes` e o documento a mostra."""
    indice = Indice(mapa)
    erros, ausencias = [], []
    destino_da_falta = ausencias if tolerante else erros      # só a estrutura do processo (ligações) é sempre erro
    processo = expandir_limites(processo, indice, destino_da_falta, TEXTO_DO_VALOR_AUSENTE if tolerante else None)
    ids_de_no = {n["id"] for n in processo["nos"]}
    for l in processo.get("ligacoes", []):
        for ponta in (l["de"], l["para"]):
            if ponta not in ids_de_no:
                erros.append("ligação cita o passo %s, que não existe" % ponta)

    nos = []
    for n in processo["nos"]:
        ancoras, alcance, ausentes = [], set(), []
        for a in n.get("ancoras", []):
            try:
                id_, metodo = indice.resolver(a)
            except KeyError as e:
                destino_da_falta.append("passo %s: %s" % (n["id"], e.args[0]))
                ausentes.append(a)
                continue
            ancoras.append({"id": id_, "metodo": metodo})
            alcance.add(id_)
        entradas = entradas_das_ancoras(indice, [(a["id"], a["metodo"]) for a in ancoras])
        tocado, alcancadas, mensagens = rastrear(indice, entradas)
        alcance |= tocado | set(alcancadas) | {c for c, _ in entradas}
        dependencias = alcancadas
        ids_ancorados = {a["id"] for a in ancoras}
        camadas = {CAMADA_DO_TIPO.get(a["id"].split(":")[0], "backend") for a in ancoras}
        camadas |= set(n.get("camadas", []))
        camadas.add(CAMADA_DA_RAIA.get(n.get("raia", "sistema"), "backend"))      # o chip da raia aparece mesmo sem âncora
        objetos = [i for i in sorted(alcance) if i.startswith("objeto:")]
        nos.append(dict(n, ancoras=ancoras, ausentes=ausentes, objetos=objetos, camadas=[c for c in ORDEM_CAMADAS if c in camadas],
                        alcance=sorted(alcance),
                        depende=[d for d in dependencias if d not in ids_ancorados], transversal=[],
                        mensagens=list(dict.fromkeys(mensagens))[:LIMITE_MENSAGENS]))
    if erros:
        sys.exit(MENSAGEM_DE_ERRO_DO_PROCESSO + "\n- ".join(erros) + DICA_DO_MODO_TOLERANTE)
    separar_transversais(nos)
    grupo = grupo_da_rotina(indice, nos)
    escopo = derivar_escopo(indice, nos, processo.get("escopo", {}).get("incluir", []), destino_da_falta)
    if erros:
        sys.exit(MENSAGEM_DE_ERRO_DO_PROCESSO + "\n- ".join(erros) + DICA_DO_MODO_TOLERANTE)
    avisos = ["não encontrado no código (modo tolerante): " + f for f in ausencias] + avisos_do_processo(indice, processo, nos)
    return dict(processo, nos=nos, raias=processo.get("raias") or RAIAS_PADRAO, grupo=grupo,
                escopo=sorted(escopo), avisos=avisos)


def entidades_para_busca(mapa):
    saida = []
    for n in mapa["nos"]:
        tipo = n["id"].split(":")[0]
        if tipo in ROTULO_DA_BUSCA:
            nome = n.get("nome") or n.get("descricao") or n["id"].split(":", 1)[1]
            saida.append({"id": n["id"], "nome": "%s.%s" % (n["entidade"], nome) if tipo == "campo" and n.get("entidade") else nome,
                          "tipo": ROTULO_DA_BUSCA[tipo]})
    return saida


def gerar(mapa, processo, destino, tolerante=False):
    resolvido = resolver_processo(mapa, processo, tolerante)
    for aviso in resolvido["avisos"]:
        print("aviso: " + aviso, file=sys.stderr)
    if not processo.get("escopo", {}).get("completo"):
        mapa = filtrar_e_marcar(mapa, set(resolvido["escopo"]), resolvido["grupo"])
    dados = {"mapa": mapa, "processo": resolvido, "entidades": entidades_para_busca(mapa)}
    with open(TEMPLATE, encoding="utf-8") as f:
        html = f.read()
    # </script> dentro do JSON fecharia o bloco: escapar o menor-que
    json_dados = json.dumps(dados, ensure_ascii=False).replace("<", "\\u003c")
    trocas = {
        "/*__TITULO__*/": "Arquitetura: %s" % resolvido["titulo"].replace("<", ""),
        "/*__NAVY900__*/": B.NAVY_900, "/*__NAVY__*/": B.NAVY_700, "/*__SLATE__*/": B.SLATE,
        "/*__VERDE__*/": B.VERDE, "/*__VERDEAPOIO__*/": B.VERDE_APOIO, "/*__CINZA__*/": B.CINZA,
        "/*__CINZACLARO__*/": B.CINZA_CLARO, "/*__DANGER__*/": B.DANGER, "/*__WARNING__*/": B.WARNING,
        "/*__FONTE__*/": B.FONT_STACK, "/*__LOGO__*/": B.LOGO_SVG, "/*__LOGO_DSTECH__*/": B.LOGO_DSTECH_SVG,
    }
    for chave, valor in trocas.items():
        html = html.replace(chave, valor)
    html = html.replace("/*__DADOS__*/", json_dados)     # por último: o JSON pode conter os marcadores acima
    os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
    with open(destino, "w", encoding="utf-8") as f:
        f.write(html)
    return destino


def main(argv):
    tolerante = "--tolerante" in argv
    argumentos = [a for a in argv if a != "--tolerante"]
    if len(argumentos) < 3:
        sys.exit("uso: python gerar_html.py <mapa.json> <processo.json> <saida.html> [--tolerante]")
    print(gerar(ler_json(argumentos[0]), ler_json(argumentos[1]), argumentos[2], tolerante))


if __name__ == "__main__":
    main(sys.argv[1:])
