"""Monta a RDM a partir das respostas da entrevista: planos com horários, totais, JSON e HTML.

Uso: python montar_rdm.py <entrevista.json>
Grava RDM_<componente>_<versão>.json e .html na pasta "saida" (padrão: pasta atual) e imprime
{"json": ..., "html": ..., "validacao": {...}}. Sai com 1 se a validação achar erro.

Os horários saem só daqui: o modelo responde a entrevista, o script calcula. O HTML traz os
dados embutidos e usa capa, contracapa e logo da skill sankhya-doc-entrega (fonte única do visual).
"""

import base64
import datetime as dt
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(AQUI)
TEMPLATE = os.path.join(SKILL, "assets", "rdm.html")
DOC_ENTREGA_SCRIPTS = os.path.join(SKILL, os.pardir, "sankhya-doc-entrega", "scripts")
sys.path.insert(0, AQUI)
from validar_rdm import hhmm, minutos, validar  # noqa: E402

MINUTOS_NO_DIA = 24 * 60

# Durações padrão em minutos; a entrevista sobrescreve em "duracoes".
DURACOES = {"backup": 10, "parar": 5, "iniciar": 10, "publicar": 10, "banco": 15,
            "conferir": 10, "validar": 15, "rollback_banco": 15, "validar_retorno": 10}

TEXTOS = {
    "addon":  {"publicar": "Publicar o add-on {c} versão {v}", "republicar": "Republicar o add-on {c} versão {v}",
               "pacote": "pacote", "nome": "do add-on {c}"},
    "modulo": {"publicar": "Importar o módulo Java {c} versão {v} (JAR)",
               "republicar": "Reimportar o módulo Java {c} versão {v} (JAR)", "pacote": "JAR", "nome": "do módulo Java {c}"},
    "script": {"publicar": None, "republicar": None, "pacote": None, "nome": "dos scripts de banco {c}"},
}

DOCUMENTOS = {"dados_gerais": "d1", "mapa_rede": "d2", "mapa_san": "d3", "outros": "d4",
              "doc_sh": "d5", "politica_backup": "d6", "monitoracao": "d7", "inventario": "d8"}
TIPOS_RDM = {"basica": "basica", "emergencial": "emerg", "modelo": "modelo", "retificadora": "retif"}


def _opcoes(e):
    tipo = e.get("tipo", "addon")
    if tipo not in TEXTOS:
        sys.exit("tipo inválido: %s (use addon, modulo ou script)" % tipo)
    banco = tipo == "script" or bool(e.get("script_banco"))
    para = bool(e.get("para_aplicacao", tipo != "script"))
    no_ar = para and bool(e.get("publicar_com_aplicacao_no_ar", False))
    resp = e.get("responsaveis", {})
    deploy = resp.get("deploy", "")
    quem = {"deploy": deploy, "banco": resp.get("banco") or deploy,
            "validacao": resp.get("validacao") or deploy, "aplicacao": resp.get("aplicacao") or deploy}
    return tipo, banco, para, no_ar, quem, {**DURACOES, **e.get("duracoes", {})}


def _passos(e):
    """Devolve (trabalho, retorno, validacao_tarefa) como listas de [minutos, tarefa, responsável]."""
    tipo, banco, para, no_ar, q, d = _opcoes(e)
    c, nova, atual = e["componente"], e["versao_nova"], e.get("versao_atual", "")
    tx = TEXTOS[tipo]
    if tipo != "script" and not atual:
        sys.exit("versao_atual é obrigatória: o plano de retorno republica essa versão.")

    # Quando a versão atual não volta republicando um pacote (ex.: tela legada em outra tecnologia,
    # recurso desligado por parâmetro), a entrevista descreve como ela volta.
    volta = e.get("retorno_versao_atual") or {}
    com_banco = " e objetos/dados de banco afetados" if banco else ""
    if tipo == "script":
        backup = "Gerar backup dos objetos e dados de banco afetados"
    elif volta.get("tarefa"):
        backup = "Gerar backup da versão %s%s" % (atual, com_banco)
    else:
        backup = "Gerar backup: %s da versão %s%s" % (tx["pacote"], atual, com_banco)
    parar = [d["parar"], "Parar a aplicação do Sankhya", q["aplicacao"]]
    iniciar = [d["iniciar"], "Iniciar a aplicação do Sankhya", q["aplicacao"]]
    scripts = [d["banco"], "Executar os scripts de banco e conferir objetos inválidos", q["banco"]]
    publicar = [d["publicar"], tx["publicar"].format(c=c, v=nova), q["deploy"]] if tx["publicar"] else None
    if volta.get("tarefa"):
        republicar = [volta.get("minutos") or d["publicar"], volta["tarefa"], volta.get("responsavel") or q["deploy"]]
    else:
        republicar = [d["publicar"], tx["republicar"].format(c=c, v=atual), q["deploy"]] if tx["republicar"] else None
    rollback = [d["rollback_banco"], "Executar scripts de rollback / restaurar objetos de banco", q["banco"]]
    extras = [[x["minutos"], x["tarefa"], x.get("responsavel") or q["deploy"]] for x in e.get("passos_extras", [])]
    reversoes = [[x["minutos"], "Reverter: %s — %s" % (x["tarefa"], x["reversao"]), x.get("responsavel") or q["deploy"]]
                 for x in e.get("passos_extras", []) if x.get("reversao")]

    # Com "publicar com a aplicação no ar", a aplicação sobe antes da publicação, nos dois planos.
    def subir_e_publicar(pub):
        meio = [iniciar, pub] if no_ar else [pub, iniciar if para else None]
        return meio if para else [pub]

    trabalho = [[d["backup"], backup, q["banco"] if banco else q["deploy"]],
                parar if para else None, scripts if banco else None,
                *subir_e_publicar(publicar), *extras,
                [d["conferir"], "Conferir versão instalada e logs de inicialização", q["deploy"]],
                [d["validar"], "Validar as funcionalidades alteradas e liberar para os usuários", q["validacao"]]]
    retorno = [parar if para else None, rollback if banco else None,
               *subir_e_publicar(republicar), *reversoes,
               [d["validar_retorno"], "Validar acessos e ambiente após o retorno", q["validacao"]]]
    limpa = lambda lista: [p for p in lista if p]  # noqa: E731
    validacao = "Validar o funcionamento %s versão %s" % (tx["nome"].format(c=c), nova)
    return limpa(trabalho), limpa(retorno), validacao, q


def _horarios(passos, inicio, data_br):
    linhas, t = [], inicio
    for duracao, tarefa, quem in passos:
        if t + duracao >= MINUTOS_NO_DIA:
            # shortcut: janela que passa da meia-noite não é suportada; trocar minutos por datetime se aparecer o caso
            sys.exit("A janela passa da meia-noite em \"%s\". Ajuste o horário de início." % tarefa)
        linhas.append([data_br, hhmm(t), hhmm(t + duracao), tarefa, quem])
        t += duracao
    return linhas, t


def montar(e, agora=None):
    agora = agora or dt.datetime.now()
    tipo, banco, para, _no_ar, _q, _d = _opcoes(e)
    data = dt.date.fromisoformat(e["data"])
    data_br = data.strftime("%d/%m/%Y")
    trabalho_p, retorno_p, validacao_txt, q = _passos(e)
    ini = minutos(e["hora"])
    trabalho, fim_trab = _horarios(trabalho_p, ini, data_br)
    retorno, fim_ret = _horarios(retorno_p, fim_trab, data_br)
    parada = next((minutos(l[1]) for l in trabalho if l[3].startswith("Parar")), None)

    nova, atual = e["versao_nova"], e.get("versao_atual", "")
    prereq = e.get("prereq") or (
        ["Scripts de banco e de rollback revisados."] if tipo == "script" else
        ["Pacote da versão %s homologado." % nova, "Pacote da versão %s disponível." % atual]
        + (["Scripts de banco e de rollback revisados."] if banco else []))
    mon, doc = e.get("monitoracao", {}), e.get("documentacao", {})
    tipo_rdm = TIPOS_RDM.get(e.get("tipo_rdm", "basica"), "basica")

    campos = {k: k == tipo_rdm for k in TIPOS_RDM.values()}
    campos.update({
        "solicitante": e.get("solicitante", ""), "cliente": e.get("cliente", ""),
        "plataforma": e.get("plataforma", "Sankhya"), "emissao": e.get("emissao") or agora.strftime("%d/%m/%Y"),
        "dataProp": data_br, "inicio": e["hora"], "durSem": hhmm(fim_trab - ini), "durCom": hhmm(fim_ret - ini),
        "indisp": hhmm(fim_trab - parada) if parada is not None else "00:00",
        "impacto": e.get("impacto", ""), "prereq": "\n".join(prereq), "obs": e.get("observacoes", ""),
        "monS": bool(mon.get("afeta")), "monN": not mon.get("afeta"), "monItens": mon.get("itens", ""),
        "bkpS": bool(e.get("coincide_backup")), "bkpN": not e.get("coincide_backup"),
        "docS": bool(doc.get("afeta")), "docN": not doc.get("afeta"), "outros": e.get("outros", ""),
    })
    campos.update({chave: nome in doc.get("itens", []) for nome, chave in DOCUMENTOS.items()})

    return {
        "gerado": agora.isoformat(timespec="seconds"),
        "campos": campos,
        "painel": {"addon": e["componente"], "vNova": nova, "vAtual": atual, "resp": q["deploy"]},
        "tabelas": {
            "objetivo": [[o] for o in e.get("objetivo", [])],
            "trabalho": trabalho, "retorno": retorno,
            "validacao": [[data_br, e["hora"], hhmm(fim_trab), validacao_txt, q["validacao"]]],
            "docs": [[x.get("documento", ""), x.get("responsavel", "")] for x in e.get("docs", [])],
            "contatos": [[x.get("atuacao", ""), x.get("nome", ""), x.get("telefone", ""), x.get("celular", ""),
                          x.get("email", "")] for x in e.get("contatos", [])],
        },
        "logo": "",
    }


def _data_uri(caminho):
    with open(caminho, "rb") as f:
        return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()


def gerar_html(rdm, titulo):
    if not os.path.isfile(os.path.join(DOC_ENTREGA_SCRIPTS, "_brand.py")):
        sys.exit("Não achei a skill sankhya-doc-entrega em %s: ela fornece capa, contracapa e logo."
                 % os.path.normpath(DOC_ENTREGA_SCRIPTS))
    sys.path.insert(0, DOC_ENTREGA_SCRIPTS)
    import _brand as B
    with open(TEMPLATE, encoding="utf-8") as f:
        doc = f.read()
    dados = json.dumps(rdm, ensure_ascii=False).replace("</", "<\\/")  # não fecha o <script> antes da hora
    fundos = ("<style>@media print{.capa{background-image:url(%s)}.contracapa{background-image:url(%s)}}</style>\n</head>"
              % (_data_uri(B.CAPA_JPG), _data_uri(B.CONTRACAPA_JPG)))
    trocas = [('<script type="application/json" id="dados">{}</script>',
               '<script type="application/json" id="dados">%s</script>' % dados),
              ("<!--LOGO-->", B.LOGO_SVG), ("</head>", fundos),
              (re.search(r"<title>.*?</title>", doc).group(0), "<title>%s</title>" % titulo)]
    for antigo, novo in trocas:
        if antigo not in doc:
            sys.exit("Template da RDM sem o marcador %r." % antigo[:40])
        doc = doc.replace(antigo, novo, 1)
    return doc


def nome_arquivo(e):
    base = "RDM_%s_%s" % (e["componente"], e["versao_nova"])
    return re.sub(r"[^\w.-]+", "_", base).strip("_")


def main():
    if len(sys.argv) != 2:
        sys.exit("uso: python montar_rdm.py <entrevista.json>")
    with open(sys.argv[1], encoding="utf-8") as f:
        entrevista = json.load(f)
    rdm = montar(entrevista)
    saida = entrevista.get("saida") or os.getcwd()
    os.makedirs(saida, exist_ok=True)
    base = os.path.join(saida, nome_arquivo(entrevista))
    with open(base + ".json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(rdm, f, ensure_ascii=False, indent=1)
    titulo = "Requisição de Mudança — %s %s" % (entrevista["componente"], entrevista["versao_nova"])
    with open(base + ".html", "w", encoding="utf-8", newline="\n") as f:
        f.write(gerar_html(rdm, titulo))
    resultado = validar(rdm)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"json": base + ".json", "html": base + ".html", "validacao": resultado},
                     ensure_ascii=False, indent=1))
    sys.exit(1 if resultado["erros"] else 0)


if __name__ == "__main__":
    main()
