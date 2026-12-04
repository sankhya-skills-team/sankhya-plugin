"""Auto-teste do extrator e do gerador do mapa de arquitetura. Executar:
python scripts/test_arquitetura.py

Monta um Addon mínimo em diretório temporário (dicionário e fontes em ISO-8859-1, como no
Sankhya) e confere o grafo extraído, a resolução das âncoras do processo e o HTML gerado.
Sem framework.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

import extrair
import gerar_html
import rascunho
import afetadas
import registrar_readme
import readme_indice
import smoke_navegador
import zipfile
from datetime import date

DICIONARIO_PEDIDO = """<?xml version="1.0" encoding="iso-8859-1" ?>
<metadados>
    <table name="MC_PEDIDO" sequenceType="M">
        <description>Pedido de cota&#231;&#227;o</description>
        <primaryKey><field name="NUPEDIDO"/></primaryKey>
        <instances>
            <instance name="MC_Pedido">
                <description>Pedido</description>
                <relationShip>
                    <relation entityName="MC_ItemPedido" relation="OneToMany">
                        <fields><field localName="NUPEDIDO" targetName="NUPEDIDO"/></fields>
                    </relation>
                </relationShip>
            </instance>
        </instances>
        <fields>
            <field name="NUPEDIDO" UITabName="__main" dataType="INTEIRO" nullable="N"><description>N&#250;mero</description></field>
            <field name="CODPARC" UITabName="__main" UIGroupName="Dados" dataType="PESQUISA" targetInstance="Parceiro" targetField="CODPARC"><description>Parceiro</description></field>
        </fields>
    </table>
</metadados>
"""
DICIONARIO_ITEM = """<?xml version="1.0" encoding="iso-8859-1" ?>
<metadados>
    <table name="MC_ITEMPEDIDO">
        <description>Parcela de entrega</description>
        <primaryKey><field name="NUPEDIDO"/><field name="SEQ"/></primaryKey>
        <instances><instance name="MC_ItemPedido"><description>Item</description></instance></instances>
        <fields><field name="NUPEDIDO" dataType="INTEIRO"><description>Pedido</description></field>
                <field name="SEQ" dataType="INTEIRO"><description>Sequ&#234;ncia</description></field></fields>
    </table>
    <view name="MC_VW_RESUMO"><description>Resumo</description>
        <instances><instance name="MC_Resumo"/></instances>
        <fields><field name="NUPEDIDO" dataType="INTEIRO"/></fields></view>
</metadados>
"""
MENU = """<?xml version="1.0" encoding="ISO-8859-1" ?>
<metadados>
    <menu id="meu-addon" description="Meu addon">
        <folder id="F1" description="Rotinas">
            <ui id="MC_UI_PEDIDO" url="/$ctx/TelaPedido.xhtml5" description="Pedido via arquivo"/>
        </folder>
        <folder id="F2" description="Cadastros">
            <dynamicForm id="MC_FORM_PEDIDO" instance="MC_Pedido" description="Pedido"/>
            <dynamicForm id="MC_FORM_ESTOQUE" instance="MC_Estoque" description="Estoque"/>
            <dynamicForm id="MC_FORM_ITEM" instance="MC_ItemPedido" description="Parcela de entrega"/>
            <ui id="MC_UI_ESTOQUE" url="/$ctx/TelaEstoque.xhtml5" description="Baixa de estoque"/>
        </folder>
    </menu>
</metadados>
"""
TELA_JS = "var SERVICO = 'meu-addon@PedidoControllerSP.'; call(SERVICO + 'analisar'); call('confirmar');"
CONTROLLER = """package br.com.exemplo.addon.pedido.controller;

import br.com.exemplo.addon.pedido.model.Entidades;
import static br.com.exemplo.addon.pedido.model.Entidades.PEDIDO;

@Controller(serviceName = "PedidoControllerSP", transactionType = EJBTransactionType.NotSupported)
public class PedidoController {
    private final PedidoRepositorio repositorio = new PedidoRepositorio();

    /** Lê o arquivo e descreve os itens. Não grava nada. */
    public String analisar(final String arquivo) throws Exception {
        if (arquivo == null) {
            throw new IllegalArgumentException("Selecione o arquivo, por favor.");
        }
        return repositorio.buscar(PEDIDO);
    }

    public void confirmar() throws Exception {
        repositorio.gravar(Entidades.ITEM);
    }
}
"""
REPOSITORIO = """package br.com.exemplo.addon.pedido.controller;

public class PedidoRepositorio {
    static final int LIMITE_BYTES = 4 * 1024 * 1024;
    static final int MAXIMO_LINHAS = 500;
    public String buscar(String entidade) { carregar("sql/saldo_pedido.sql"); return dao("TGFPRO").find(entidade); }
    public void gravar(String entidade) { dao("STP_FECHA_PEDIDO").call(); }
}
"""
ENTIDADES = """package br.com.exemplo.addon.pedido.model;

public final class Entidades {
    public static final String PEDIDO = "MC_Pedido";
    public static final String ITEM = "MC_ItemPedido";
}
"""
LISTENER = """package br.com.exemplo.addon.pedido.listener;

@Listener(instanceNames = {"MC_Pedido"})
public class PedidoListener extends PersistenceEventAdapter {
    public void beforeInsert(PersistenceEvent e) throws Exception {
        throw new MGEModelException("O pedido não pode ser alterado depois de gravado.");
    }
}
"""

BOTAO_LITERAL = """package br.com.exemplo.addon.pedido.action;

@ActionButton(value = "Recalcular pedido", description = "ignorado")
public class RecalcularPedidoAction {
    private static final int MAXIMO_LINHAS = 500;
    private static final String SISTEMA = "ERP";
    private static final int BYTES = 4 * 1024 * 1024;
    private static final int MB = 1024 * 1024;
    void a(int linhas, boolean x) {
        throw new IllegalStateException("Limite de " + MAXIMO_LINHAS + " linhas (" + linhas + ") no " + SISTEMA + " excedido.");
    }
    void d() {
        throw new IllegalStateException("Maior que " + BYTES / MB + " MB.");
    }
    void b(boolean x) {
        throw new IllegalStateException(x ? "um texto" : "outro texto");
    }
    void c(Exception e) {
        throw new RuntimeException(e.getMessage());
    }
}
"""
BOTAO_CONSTANTE = """package br.com.exemplo.addon.pedido.action;

@ActionButton(name = ROTULO)
public class AprovarPedidoAction {
    private static final String ROTULO = "Aprovar pedido";
}
"""
BOTAO_PROCEDURE = """package br.com.exemplo.addon.pedido.action;

/**
 * Botão "Gerar remessa" (roda a procedure STP_GERA_REMESSA). Cria a remessa do pedido.
 *
 * @author alguem
 */
@ActionButton
public class GerarRemessaAction { }
"""

DICIONARIO_ESTOQUE = """<?xml version="1.0" encoding="iso-8859-1" ?>
<metadados>
    <table name="MC_ESTOQUE">
        <description>Saldo de estoque</description>
        <primaryKey><field name="CODEST"/></primaryKey>
        <instances><instance name="MC_Estoque"><description>Estoque</description></instance></instances>
        <fields><field name="CODEST" dataType="INTEIRO"><description>C&#243;digo</description></field></fields>
    </table>
</metadados>
"""
ESTOQUE_CONTROLLER = """package br.com.exemplo.addon.estoque.controller;

@Controller(serviceName = "EstoqueControllerSP")
public class EstoqueController {
    private static final String CONSULTA_DA_BAIXA = "/sql/baixa_estoque.sql";
    public void baixar() throws Exception {
        dao("MC_Estoque").update();
        dao("MC_Pedido").find();
        dao("STP_ESTOQUE_BAIXA").call();
        carregar(CONSULTA_DA_BAIXA);
    }
}
"""
TELA_ESTOQUE_JS = "var S = 'meu-addon@EstoqueControllerSP.'; call(S + 'baixar');"

DBSCRIPT_V1 = """<?xml version="1.0" encoding="ISO-8859-1" ?>
<scripts>
    <!-- V1 - Auditoria e fechamento do pedido. Segunda frase do comentario. -->
    <sql nomeTabela="MC_PEDIDO" ordem="1" executar="SE_NAO_EXISTIR" tipoObjeto="TRIGGER" nomeObjeto="TRG_MC_PEDIDO" descricao="Audita o pedido">
        <oracle>CREATE TRIGGER TRG_MC_PEDIDO BEFORE UPDATE ON MC_PEDIDO BEGIN NULL; END;</oracle>
        <mssql>SELECT 1</mssql>
    </sql>
    <sql ordem="2" executar="SEMPRE" tipoObjeto="PROCEDURE" nomeObjeto="STP_FECHA_PEDIDO" descricao="Fecha o pedido">
        <oracle>CREATE PROCEDURE STP_FECHA_PEDIDO AS BEGIN NULL; END;</oracle>
    </sql>
    <sql nomeTabela="TGFPRO" ordem="3" executar="SE_NAO_EXISTIR" tipoObjeto="INDEX" nomeObjeto="MC_TGFPRO_I01" descricao="Indice de produto">
        <oracle>CREATE INDEX MC_TGFPRO_I01 ON TGFPRO (CODPROD)</oracle>
    </sql>
    <sql ordem="4" executar="SEMPRE" tipoObjeto="PROCEDURE" nomeObjeto="STP_ESTOQUE_BAIXA" descricao="Baixa o estoque">
        <oracle>CREATE PROCEDURE STP_ESTOQUE_BAIXA AS BEGIN NULL; END;</oracle>
    </sql>
</scripts>
"""

SQL_SALDO = """-- Saldo do pedido por parceiro. Usado na analise.
SELECT P.NUPEDIDO, X.CODPROD, X.AD_COR
  FROM MC_PEDIDO P            -- MC_ESTOQUE em comentario nao conta
  JOIN TGFPRO X ON X.CODPROD = P.NUPEDIDO
 WHERE P.CODPARC = 'MC_ESTOQUE'
"""
SQL_BAIXA = "UPDATE MC_ESTOQUE SET CODEST = 1"

PROCESSO = {
    "titulo": "Pedido por arquivo",
    "nos": [
        {"id": "a", "raia": "usuario", "coluna": 0, "titulo": "Anexa o arquivo",
         "ancoras": ["tela:TelaPedido"]},
        {"id": "b", "raia": "sistema", "coluna": 1, "titulo": "Analisa",
         "ancoras": ["servico:PedidoControllerSP#analisar", "classe:PedidoRepositorio"]},
        {"id": "c", "raia": "dados", "coluna": 2, "titulo": "Grava", "ancoras": ["tabela:MC_ITEMPEDIDO", "tabela:Parceiro"]},
    ],
    "ligacoes": [{"de": "a", "para": "b"}, {"de": "b", "para": "c"}],
    "cartoes": [{"titulo": "Limites", "itens": ["Arquivo acima de {{PedidoRepositorio.LIMITE_BYTES|mb}} é recusado", "Até {{PedidoRepositorio.MAXIMO_LINHAS}} linhas"]}],
}


def gravar(raiz, caminho, texto, codificacao="iso-8859-1"):
    destino = os.path.join(raiz, caminho)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "wb") as f:
        f.write(texto.encode(codificacao))


DICIONARIO_NATIVA = """<?xml version="1.0" encoding="iso-8859-1" ?>
<metadados>
    <nativeTable name="TGFCAB">
        <fields>
            <field name="NUNOTA" dataType="INTEIRO"><description>Nota</description></field>
            <field name="MC_PEDIDOORIGEM" dataType="INTEIRO"><description>Pedido de origem</description></field>
        </fields>
    </nativeTable>
</metadados>
"""
DASHBOARD_PEDIDO = """<dashboard titulo="Painel de Pedidos" descricao="" grupo="Pedidos">
    <layout><container orientacao="V" tamanhoRelativo="100"><gadget id="1" /></container></layout>
    <gadgetSS nugdg="1" titulo="Painel de Pedidos">
        <gadget><level id="01P" description="Principal"><container orientacao="V" tamanhoRelativo="100">
            <html5component id="h" entryPoint="painel-pedido.jsp"/>
            <chart id="c" type="column"><title><![CDATA[Pedidos]]></title>
                <expression type="sql" data-source="MGEDS"><![CDATA[SELECT COUNT(*) QTD FROM MC_PEDIDO P JOIN TGFPRO R ON 1 = 1]]></expression>
            </chart>
        </container></level></gadget>
    </gadgetSS>
</dashboard>
"""
RELATORIO_PEDIDO = """<?xml version="1.0" encoding="UTF-8"?>
<jasperReport xmlns="http://jasperreports.sourceforge.net/jasperreports" name="relatorio_pedido" pageWidth="842">
    <queryString><![CDATA[SELECT P.NUPEDIDO FROM MC_PEDIDO P, TGFPAR X]]></queryString>
</jasperReport>
"""


def montar_projeto(raiz):
    gravar(raiz, "datadictionary/MC_PEDIDO.xml", DICIONARIO_PEDIDO)
    gravar(raiz, "datadictionary/MC_ITEMPEDIDO.xml", DICIONARIO_ITEM)
    gravar(raiz, "datadictionary/MC_ESTOQUE.xml", DICIONARIO_ESTOQUE)
    gravar(raiz, "vc/src/main/webapp/html5/TelaEstoque/TelaEstoque.js", TELA_ESTOQUE_JS, "utf-8")
    gravar(raiz, "model/src/main/java/br/com/exemplo/addon/estoque/controller/EstoqueController.java", ESTOQUE_CONTROLLER)
    gravar(raiz, "model/src/main/resources/sql/saldo_pedido.sql", SQL_SALDO, "utf-8")
    gravar(raiz, "model/src/main/resources/sql/baixa_estoque.sql", SQL_BAIXA, "utf-8")
    gravar(raiz, "docs/ignorado.sql", "SELECT 1 FROM MC_PEDIDO", "utf-8")
    gravar(raiz, "dbscripts/V1.xml", DBSCRIPT_V1)
    gravar(raiz, "datadictionary/MC_NATIVA.xml", DICIONARIO_NATIVA)
    gravar(raiz, "dashboards/painel-pedido.xml", DASHBOARD_PEDIDO)
    gravar(raiz, "dashboards/html/painel-pedido.jsp", "<html><title>Painel citado</title></html>", "utf-8")
    gravar(raiz, "reports/pedido/pedido.jrxml", RELATORIO_PEDIDO, "utf-8")
    gravar(raiz, ".claude/worktrees/x/dashboards/copia.xml", DASHBOARD_PEDIDO)          # cópia de agente: ignorada
    gravar(raiz, "datadictionary/menu.xml", MENU)
    gravar(raiz, "vc/src/main/webapp/html5/TelaPedido/TelaPedido.js", TELA_JS, "utf-8")
    base = "model/src/main/java/br/com/exemplo/addon/pedido/"
    gravar(raiz, base + "controller/PedidoController.java", CONTROLLER)
    gravar(raiz, base + "controller/PedidoRepositorio.java", REPOSITORIO)
    gravar(raiz, base + "model/Entidades.java", ENTIDADES)
    gravar(raiz, base + "action/RecalcularPedidoAction.java", BOTAO_LITERAL)
    gravar(raiz, base + "action/AprovarPedidoAction.java", BOTAO_CONSTANTE)
    gravar(raiz, base + "action/GerarRemessaAction.java", BOTAO_PROCEDURE)
    gravar(raiz, base + "listener/PedidoListener.java", LISTENER)
    gravar(raiz, "model/buildGradle/classes/Ignorada.java", "package x; class Ignorada {}")   # build é ignorado


def aresta(mapa, de, para, tipo, detalhe=None):
    return any(a["de"] == de and a["para"] == para and a["tipo"] == tipo
               and (detalhe is None or a.get("detalhe") == detalhe) for a in mapa["arestas"])


def testar_extrator(raiz):
    mapa = extrair.montar(raiz)
    nos = {n["id"]: n for n in mapa["nos"]}
    pedido = nos["tabela:MC_PEDIDO"]
    assert pedido["descricao"] == "Pedido de cotação" and pedido["chave"] == ["NUPEDIDO"], pedido
    assert [c["aba"] for c in pedido["campos"]] == ["__main", "__main"] and pedido["campos"][1]["grupo"] == "Dados"
    assert nos["tabela:MC_VW_RESUMO"]["tipo"] == "view"
    assert aresta(mapa, "tabela:MC_PEDIDO", "tabela:MC_ITEMPEDIDO", "relaciona"), "relação OneToMany"
    assert aresta(mapa, "tabela:MC_PEDIDO", "tabela:Parceiro", "relaciona"), "lookup de campo vira relação"
    assert nos["tabela:Parceiro"]["tipo"] == "externa"

    assert nos["tela:TelaPedido"]["camada"] == "front" and nos["tela:TelaPedido"]["descricao"] == "Pedido via arquivo"
    assert nos["tela:TelaPedido"]["arquivos"], "arquivos da tela"
    assert aresta(mapa, "cadastro:MC_FORM_PEDIDO", "tabela:MC_PEDIDO", "mostra"), "dynamicForm -> tabela"

    classe = "classe:br.com.exemplo.addon.pedido.controller.PedidoController"
    assert nos["servico:PedidoControllerSP"]["metodos"] == ["analisar", "confirmar"]
    assert aresta(mapa, "tela:TelaPedido", "servico:PedidoControllerSP", "chama", "analisar")
    assert aresta(mapa, "tela:TelaPedido", "servico:PedidoControllerSP", "chama", "confirmar")
    assert aresta(mapa, classe, "classe:br.com.exemplo.addon.pedido.controller.PedidoRepositorio", "usa")
    # constante por import estático e por qualificação, e tabela nativa pelo prefixo
    assert aresta(mapa, classe, "tabela:MC_PEDIDO", "acessa", "MC_Pedido"), "import static"
    assert aresta(mapa, classe, "tabela:MC_ITEMPEDIDO", "acessa", "MC_ItemPedido"), "constante qualificada"
    repositorio = "classe:br.com.exemplo.addon.pedido.controller.PedidoRepositorio"
    assert aresta(mapa, repositorio, "tabela:TGFPRO", "acessa", "TGFPRO"), "tabela nativa por literal"
    assert aresta(mapa, "classe:br.com.exemplo.addon.pedido.listener.PedidoListener", "tabela:MC_PEDIDO", "observa")
    assert nos[classe]["mensagens"] == ["Selecione o arquivo, por favor."]
    assert nos["classe:br.com.exemplo.addon.pedido.listener.PedidoListener"]["mensagens"] == \
        ["O pedido não pode ser alterado depois de gravado."], "ISO-8859-1 mal decodificado"
    botoes = {n["nome"]: n["descricao"] for n in mapa["nos"] if n.get("botao")}
    assert botoes == {"RecalcularPedidoAction": "Recalcular pedido", "AprovarPedidoAction": "Aprovar pedido",
                      "GerarRemessaAction": 'Botão "Gerar remessa" (roda a procedure STP_GERA_REMESSA)'}, botoes
    msgs = nos["classe:br.com.exemplo.addon.pedido.action.RecalcularPedidoAction"]["mensagens"]
    assert msgs == ["Limite de 500 linhas (…) no ERP excedido.", "Maior que 4 MB."], msgs      # concatenação inteira; ternário e getMessage() ficam de fora
    assert not nos[classe].get("botao"), "controller não é botão"
    # objetos de banco dos dbscripts: tipo, tabela, dialetos, script; chamada por Java pelo nome
    trg, proc = nos["objeto:TRG_MC_PEDIDO"], nos["objeto:STP_FECHA_PEDIDO"]
    assert (trg["tipoObjeto"], trg["tabela"], trg["dialetos"], trg["descricao"]) == ("TRIGGER", "MC_PEDIDO", ["oracle", "mssql"], "Audita o pedido"), trg
    assert trg["scripts"][0]["arquivo"] == "dbscripts/V1.xml" and trg["scripts"][0]["titulo"].startswith("V1 - Auditoria"), trg["scripts"]
    assert aresta(mapa, "objeto:TRG_MC_PEDIDO", "tabela:MC_PEDIDO", "sobre")
    repositorio_id = "classe:br.com.exemplo.addon.pedido.controller.PedidoRepositorio"
    assert aresta(mapa, repositorio_id, "objeto:STP_FECHA_PEDIDO", "executa") and not aresta(mapa, repositorio_id, "objeto:MC_TGFPRO_I01", "executa")
    saldo, baixa = nos["objeto:sql/saldo_pedido.sql"], nos["objeto:sql/baixa_estoque.sql"]
    assert saldo["tipoObjeto"] == "SQL" and saldo["origem"] == "recurso" and saldo["operacoes"] == ["SELECT"], saldo
    assert saldo["descricao"] == "Saldo do pedido por parceiro" and saldo["scripts"][0]["arquivo"].endswith("resources/sql/saldo_pedido.sql"), saldo
    assert saldo["tabelas"] == ["tabela:MC_PEDIDO", "tabela:TGFPRO"], "tabelas do SQL: sem comentário, sem texto, sem coluna AD_"
    assert baixa["operacoes"] == ["UPDATE"] and baixa["tabelas"] == ["tabela:MC_ESTOQUE"] and "objeto:docs/ignorado.sql" not in nos
    assert aresta(mapa, "objeto:sql/saldo_pedido.sql", "tabela:MC_PEDIDO", "toca")
    assert aresta(mapa, repositorio_id, "objeto:sql/saldo_pedido.sql", "executa"), "caminho em texto literal"
    estoque_id = "classe:br.com.exemplo.addon.estoque.controller.EstoqueController"
    assert aresta(mapa, estoque_id, "objeto:sql/baixa_estoque.sql", "executa") and not aresta(mapa, estoque_id, "objeto:sql/saldo_pedido.sql", "executa")
    assert nos[estoque_id]["fluxo"]["baixar"]["objetos"] == ["objeto:STP_ESTOQUE_BAIXA", "objeto:sql/baixa_estoque.sql"], "constante da classe"
    assert mapa["estatisticas"]["objetosDeBanco"] == 6
    assert "classe:x.Ignorada" not in nos and mapa["meta"]["prefixoDePacote"] == "br.com.exemplo.addon"
    assert not any(n["id"].startswith("classe:") and n["nome"] == "Ignorada" for n in mapa["nos"]), "pasta de build lida"
    return mapa


def nos_do(mapa):
    return {n["id"]: n for n in mapa["nos"]}


def mapa_limites(mapa):
    return next(n for n in mapa["nos"] if n["id"].endswith(".PedidoRepositorio"))["limites"]


def testar_processo(mapa):
    resolvido = gerar_html.resolver_processo(mapa, PROCESSO)
    passo = {n["id"]: n for n in resolvido["nos"]}
    assert passo["a"]["camadas"] == ["front"]
    assert passo["b"]["camadas"] == ["backend"] and passo["b"]["ancoras"][0] == {"id": "servico:PedidoControllerSP", "metodo": "analisar"}
    assert passo["c"]["camadas"] == ["banco"]
    assert "tabela:MC_PEDIDO" in passo["b"]["alcance"], "alcance do serviço inclui o que a classe acessa"
    assert resolvido["cartoes"][0]["itens"] == ["Arquivo acima de 4 MB é recusado", "Até 500 linhas"], resolvido["cartoes"]
    assert mapa_limites(mapa)["LIMITE_BYTES"] == 4194304
    for ruim in ("{{PedidoRepositorio.NAO_EXISTE}}", "{{ClasseFantasma.X}}"):
        try:
            gerar_html.resolver_processo(mapa, dict(PROCESSO, cartoes=[{"titulo": "x", "itens": [ruim]}]))
        except SystemExit as e:
            assert ruim in str(e.code), e.code
        else:
            raise AssertionError("limite inexistente aceito: %s" % ruim)
    assert passo["b"]["mensagens"] == ["Selecione o arquivo, por favor."]
    assert "tabela:TGFPRO" in passo["b"]["alcance"]

    # rastreio por método: cada passo só alcança o que os métodos dele chamam
    def passo_com(ancora):
        return gerar_html.resolver_processo(mapa, dict(PROCESSO, nos=[dict(PROCESSO["nos"][0], ancoras=[ancora])], ligacoes=[]))["nos"][0]
    analisa, confirma = passo_com("servico:PedidoControllerSP#analisar"), passo_com("servico:PedidoControllerSP#confirmar")
    assert {"tabela:MC_PEDIDO", "tabela:TGFPRO"} <= set(analisa["alcance"]) and "tabela:MC_ITEMPEDIDO" not in analisa["alcance"], analisa["alcance"]
    assert "tabela:MC_ITEMPEDIDO" in confirma["alcance"] and not {"tabela:MC_PEDIDO", "tabela:TGFPRO"} & set(confirma["alcance"]), confirma["alcance"]
    assert [d.split(".")[-1] for d in analisa["depende"]] == ["PedidoRepositorio"], analisa["depende"]
    assert [d.split(".")[-1] for d in confirma["depende"]] == ["PedidoRepositorio"] and confirma["mensagens"] == [], confirma
    assert confirma["objetos"] == ["objeto:STP_FECHA_PEDIDO"] and analisa["objetos"] == ["objeto:sql/saldo_pedido.sql"], (confirma["objetos"], analisa["objetos"])
    sem_metodo = passo_com("classe:PedidoController")           # só a classe: todos os métodos dela
    assert {"tabela:MC_PEDIDO", "tabela:MC_ITEMPEDIDO", "tabela:TGFPRO"} <= set(sem_metodo["alcance"])
    # Javadoc do método vira descrição no painel
    assert nos_do(mapa)["servico:PedidoControllerSP"] and         nos_do(mapa)["classe:br.com.exemplo.addon.pedido.controller.PedidoController"]["descricoesDosMetodos"] == {"analisar": "Lê o arquivo e descreve os itens"}
    # entidade gravada que o título não cita vira aviso; citada, some
    assert any("parcela de entrega" in a for a in gerar_html.resolver_processo(mapa, PROCESSO)["avisos"]), "aviso de entidade sem citação"
    citado = gerar_html.resolver_processo(mapa, dict(PROCESSO, titulo="Pedido por arquivo e itens", descricao="Grava a parcela de entrega."))
    assert not [a for a in citado["avisos"] if "parcela de entrega" in a], citado["avisos"]
    # classe que quase todo passo usa sai de "Também usa" e vira transversal
    quatro = dict(PROCESSO, nos=[dict(PROCESSO["nos"][1], id="q%d" % i, coluna=i, ancoras=["servico:PedidoControllerSP#analisar"]) for i in range(4)], ligacoes=[])
    for n in gerar_html.resolver_processo(mapa, quatro)["nos"]:
        assert n["depende"] == [] and [c.split(".")[-1] for c in n["transversal"]] == ["PedidoRepositorio"], n
    # rascunho a partir da tela: passos e âncoras prontos, texto marcado como rascunho
    r = rascunho.montar_rascunho(mapa, "tela:TelaPedido")
    ancoras = [a for n in r["nos"] for a in n["ancoras"]]
    assert "servico:PedidoControllerSP#analisar" in ancoras and "servico:PedidoControllerSP#confirmar" in ancoras and ancoras.count("tela:TelaPedido") == 2
    assert all(n["descricao"].startswith("A escrever") for n in r["nos"]) and len(r["ligacoes"]) == len(r["nos"]) - 1
    assert len(gerar_html.resolver_processo(mapa, r)["avisos"]) >= len(r["nos"]), "rascunho esquecido deve gerar aviso"
    com_botao = gerar_html.resolver_processo(mapa, dict(PROCESSO, nos=[dict(PROCESSO["nos"][0], ancoras=["botao:GerarRemessaAction"])], ligacoes=[]))
    assert com_botao["nos"][0]["ancoras"][0]["id"].endswith(".GerarRemessaAction")
    for ruim, trecho in ((["botao:PedidoController"], "não é um botão"), (["tela:Inexistente"], "tela:Inexistente não existe"),
                         (["servico:PedidoControllerSP#naoExiste"], "naoExiste"),
                         (["classe:Entidades", "classe:Entidades2"], "Entidades2")):
        try:
            gerar_html.resolver_processo(mapa, dict(PROCESSO, nos=[dict(PROCESSO["nos"][0], ancoras=ruim)]))
        except SystemExit as e:
            assert trecho in str(e.code), e.code
        else:
            raise AssertionError("âncora inválida aceita: %s" % ruim)


def testar_escopo(mapa):
    """Duas rotinas no mesmo projeto: o documento de uma só traz o que ela alcança, e marca o que é de outro pacote."""
    pedido = gerar_html.resolver_processo(mapa, PROCESSO)
    escopo = set(pedido["escopo"])
    assert pedido["grupo"] == "pedido", pedido["grupo"]
    assert {"tela:TelaPedido", "servico:PedidoControllerSP", "cadastro:MC_FORM_PEDIDO", "tabela:MC_PEDIDO", "tabela:MC_ITEMPEDIDO"} <= escopo
    assert not {"tela:TelaEstoque", "servico:EstoqueControllerSP", "cadastro:MC_FORM_ESTOQUE", "tabela:MC_ESTOQUE"} & escopo, escopo
    # banco: trigger sobre tabela da rotina e procedure chamada pelo código dela entram; índice em tabela nativa e procedure de outra rotina não
    assert {"objeto:TRG_MC_PEDIDO", "objeto:STP_FECHA_PEDIDO", "objeto:sql/saldo_pedido.sql"} <= escopo, escopo
    assert not {"objeto:MC_TGFPRO_I01", "objeto:STP_ESTOQUE_BAIXA", "objeto:sql/baixa_estoque.sql"} & escopo, escopo
    filtrado = gerar_html.filtrar_e_marcar(mapa, escopo, pedido["grupo"])
    nos = nos_do(filtrado)
    assert nos["tabela:MC_PEDIDO"]["compartilhado"] == ["estoque"], "tabela também tocada por outro pacote"
    assert "compartilhado" not in nos["tabela:MC_ITEMPEDIDO"]
    assert "tabela:MC_ESTOQUE" not in nos and filtrado["estatisticas"]["servicos"] == 1 and filtrado["meta"]["escopo"]["totalClasses"] > filtrado["meta"]["escopo"]["classes"]
    assert all(a["de"] in nos and a["para"] in nos for a in filtrado["arestas"]), "aresta solta no mapa filtrado"

    # faltou a rotina de estoque: citar a tela basta, o resto é derivado
    com_estoque = gerar_html.resolver_processo(mapa, dict(PROCESSO, escopo={"incluir": ["tela:TelaEstoque"]}))
    assert {"tela:TelaEstoque", "servico:EstoqueControllerSP", "cadastro:MC_FORM_ESTOQUE", "tabela:MC_ESTOQUE", "objeto:STP_ESTOQUE_BAIXA", "objeto:sql/baixa_estoque.sql"} <= set(com_estoque["escopo"])
    com_indice = gerar_html.resolver_processo(mapa, dict(PROCESSO, escopo={"incluir": ["objeto:MC_TGFPRO_I01"]}))
    assert "objeto:MC_TGFPRO_I01" in com_indice["escopo"], "objeto de banco pode ser forçado no escopo"
    assert filtrado["estatisticas"]["objetosDeBanco"] == 3
    classe_estoque = next(n for n in gerar_html.filtrar_e_marcar(mapa, set(com_estoque["escopo"]), "pedido")["nos"] if n["id"].endswith(".EstoqueController"))
    assert classe_estoque["compartilhado"] == ["estoque"]
    try:
        gerar_html.resolver_processo(mapa, dict(PROCESSO, escopo={"incluir": ["tela:Fantasma"]}))
    except SystemExit as e:
        assert "escopo.incluir" in str(e.code) and "tela:Fantasma" in str(e.code), e.code
    else:
        raise AssertionError("escopo.incluir inexistente aceito")
    assert len(gerar_html.filtrar_e_marcar(mapa, set(n["id"] for n in mapa["nos"]), "pedido")["nos"]) == len(mapa["nos"])


def testar_modo_tolerante(mapa, tmp):
    """Âncora que sumiu do código derruba a geração; com --tolerante gera, avisa e marca o passo."""
    quebrado = dict(PROCESSO, nos=[dict(n) for n in PROCESSO["nos"]])
    quebrado["nos"][1]["ancoras"] = PROCESSO["nos"][1]["ancoras"] + ["classe:ClasseQueSumiu", "servico:PedidoControllerSP#metodoQueSumiu"]
    quebrado["cartoes"] = [{"titulo": "x", "itens": ["Limite {{ClasseQueSumiu.MAXIMO}}"]}]
    try:
        gerar_html.resolver_processo(mapa, quebrado)
    except SystemExit as e:
        assert "ClasseQueSumiu" in str(e.code) and "--tolerante" in str(e.code), e.code
    else:
        raise AssertionError("âncora ausente aceita sem --tolerante")
    resolvido = gerar_html.resolver_processo(mapa, quebrado, tolerante=True)
    passo = next(n for n in resolvido["nos"] if n["id"] == "b")
    assert passo["ausentes"] == ["classe:ClasseQueSumiu", "servico:PedidoControllerSP#metodoQueSumiu"], passo["ausentes"]
    assert [a["id"] for a in passo["ancoras"]] == [a["id"] for a in gerar_html.resolver_processo(mapa, PROCESSO)["nos"][1]["ancoras"]]
    assert any("ClasseQueSumiu" in a for a in resolvido["avisos"])
    assert resolvido["cartoes"][0]["itens"] == ["Limite (valor não encontrado no código)"]
    # ligação para passo inexistente continua erro, mesmo tolerante
    try:
        gerar_html.resolver_processo(mapa, dict(PROCESSO, ligacoes=[{"de": "a", "para": "zz"}]), tolerante=True)
    except SystemExit:
        pass
    else:
        raise AssertionError("ligação inválida aceita no modo tolerante")
    saida = os.path.join(tmp, "tolerante.html")
    gerar_html.gerar(mapa, quebrado, saida, tolerante=True)
    assert "ausentes" in open(saida, encoding="utf-8").read()


def testar_afetadas(mapa):
    """O aviso de "processo possivelmente defasado" olha só o escopo da rotina, não o diff inteiro do projeto."""
    base = "model/src/main/java/br/com/exemplo/addon/"
    da_rotina = [base + "pedido/controller/PedidoController.java", base + "pedido/listener/PedidoListener.java",
                 "datadictionary/MC_PEDIDO.xml", "vc/src/main/webapp/html5/TelaPedido/TelaPedido.js", "dbscripts/V1.xml"]
    de_outra = [base + "estoque/controller/EstoqueController.java", "datadictionary/MC_ESTOQUE.xml", "README.md",
                "vc/src/main/webapp/html5/TelaEstoque/TelaEstoque.js"]
    r = afetadas.afetadas(mapa, PROCESSO, de_outra + da_rotina)
    assert r["pacote"] == "pedido" and r["rotina"] == "Pedido por arquivo", r
    assert r["arquivos"] == da_rotina, r["arquivos"]
    assert afetadas.afetadas(mapa, PROCESSO, de_outra)["arquivos"] == []
    r2 = afetadas.afetadas(mapa, dict(PROCESSO, escopo={"incluir": ["tela:TelaEstoque"]}), de_outra)
    assert base + "estoque/controller/EstoqueController.java" in r2["arquivos"], "escopo.incluir amplia o que é da rotina"


METADATA_MODULO = """<?xml version="1.0" encoding="ISO-8859-1"?>
<metadata><instances>
 <instance name="AD_MODULO" isUpdate="false">
  <instanceDescription><![CDATA[Cadastro do módulo]]></instanceDescription>
  <tableInfo name="AD_MODULO" sequenceType="A" sequenceField="ID">
    <category><![CDATA[Minha Pasta]]></category>
    <telaDescription><![CDATA[Tela do módulo. A ação "Gerar" cria os itens.]]></telaDescription>
    <tableDescription><![CDATA[Cadastro do módulo]]></tableDescription>
    <primaryKey><ID /></primaryKey>
  </tableInfo>
  <fields>
    <field name="ID" dataType="I" allowNull="N" size="10"><description><![CDATA[ID]]></description></field>
    <field name="CODPROD" dataType="I" allowNull="S"><description><![CDATA[Produto]]></description>
      <properties><prop name="UITabName"><![CDATA[__main]]></prop><prop name="readOnly"><![CDATA[S]]></prop></properties></field>
  </fields>
  <relationShip>
    <relation entityName="Produto" type="I"><targetInfo systemInstance="S" tableName="TGFPRO" />
      <fields><field localName="CODPROD" targetName="CODPROD" /></fields></relation>
  </relationShip>
  <actions><action type="RJ"><description><![CDATA[Gerar itens]]></description>
    <actionConfig><javaCall className="br.com.exemplo.dstech.demanda.actionbutton.GerarAction" entityName="AD_MODULO" /></actionConfig>
    <moduleName><![CDATA[MODULO TESTE]]></moduleName></action></actions>
  <events><event type="RJ"><description><![CDATA[BLOQUEAR EDICAO]]></description>
    <eventConfig><javaCall className="br.com.exemplo.dstech.demanda.event.BloquearEvent" entityName="AD_MODULO" /></eventConfig></event></events>
 </instance>
</instances></metadata>
"""
PACOTE_MODULO = "Java/src/br/com/exemplo/dstech/demanda/"
FONTES_MODULO = {
    "actionbutton/GerarAction.java": """package br.com.exemplo.dstech.demanda.actionbutton;

import br.com.exemplo.dstech.demanda.component.GerarComponent;

/**
 * Botao de Acao: gera os itens do modulo.
 *
 * Configuracao no Sankhya:
 *   - Entidade: AD_MODULO
 */
public class GerarAction implements AcaoRotinaJava {
    @Override
    public void doAction(ContextoAcao ctx) throws Exception {
        new GerarComponent().gerar();
    }
}
""",
    "actionbutton/SubstituirAction.java": """package br.com.exemplo.dstech.demanda.actionbutton;

/**
 * Botao de Acao: substitui as datas dos itens.
 *
 * Configuracao no Sankhya:
 *   - Entidade: ItemNota (tela TGFITE)
 *   - Tipo: Acao de Rotina Java
 *   - Classe: br.com.exemplo.dstech.demanda.actionbutton.SubstituirAction
 *   - Descricao sugerida: "Substituir tudo"
 *   - Parametros do botao (tipo Data):
 *       DTDE   -- "De qual data?"
 *       DTPARA -- "Para qual data?"
 */
public class SubstituirAction implements AcaoRotinaJava {
    @Override
    public void doAction(ContextoAcao ctx) throws Exception {
        ctx.getParam("DTDE");
    }
}
""",
    "event/BloquearEvent.java": """package br.com.exemplo.dstech.demanda.event;

/**
 * Configuracao no Sankhya:
 *   Entidade      : AD_MODULO
 *   Tipo          : Evento Programavel (Before Update)
 *   Classe Java   : br.com.exemplo.dstech.demanda.event.BloquearEvent
 */

public class BloquearEvent implements EventoProgramavelJava {
    @Override
    public void beforeUpdate(PersistenceEvent event) throws Exception {
        throw new MGEModelException("Registro processado não pode ser alterado.");
    }

    @Override public void beforeInsert(PersistenceEvent event) throws Exception {}
    @Override public void afterInsert(PersistenceEvent event) throws Exception {}
    @Override public void beforeDelete(PersistenceEvent event) throws Exception {}
    @Override public void afterUpdate(PersistenceEvent event) throws Exception {}
    @Override public void afterDelete(PersistenceEvent event) throws Exception {}
    @Override public void beforeCommit(TransactionContext tranCtx) throws Exception {}
}
""",
    "component/GerarComponent.java": """package br.com.exemplo.dstech.demanda.component;

import br.com.exemplo.dstech.demanda.repository.ModuloRepository;

public class GerarComponent {
    public void gerar() throws Exception {
        ModuloRepository.buscar();
    }
}
""",
    "repository/ModuloRepository.java": """package br.com.exemplo.dstech.demanda.repository;

import br.com.exemplo.dstech.demanda.enums.AdicionalEntityNames;

public class ModuloRepository {
    private static final String PARAM_LIBERA = "AD_LIBERA";
    private static final String CAMPO_DEFINIDO = "AD_SITUACAO";
    private static final String CAMPO_SO_NO_CODIGO = "AD_OBSERVACAO";

    public static void buscar() throws Exception {
        dao(AdicionalEntityNames.MODULO).find();
        dao(AdicionalEntityNames.PREVISAO).find();
        carregar("sql/itens.sql");
        executar("STP_GERA_ITENS");
        consultar("VW_ITENS");
        Object liberado = MGECoreParameter.getParameter(PARAM_LIBERA);
        dao(AdicionalEntityNames.MODULO).set(CAMPO_DEFINIDO, CAMPO_SO_NO_CODIGO);
    }
}
""",
    "enums/AdicionalEntityNames.java": """package br.com.exemplo.dstech.demanda.enums;

public final class AdicionalEntityNames {
    /** Mestre do modulo (tabela AD_MODULO). */
    public static final String MODULO = "AD_MODULO";

    /** Instancia de TGFDTP (previsao de entrega). */
    public static final String PREVISAO = "PrevisaoEntrega";
}
""",
}
PROCESSO_MODULO = {
    "titulo": "Geração dos itens do módulo",
    "nos": [
        {"id": "m1", "raia": "usuario", "coluna": 0, "titulo": "Aciona Gerar", "ancoras": ["cadastro:AD_MODULO", "botao:GerarAction"]},
        {"id": "m2", "raia": "sistema", "coluna": 1, "titulo": "Gera", "ancoras": ["classe:GerarComponent"]},
        {"id": "m3", "raia": "dados", "coluna": 2, "titulo": "Grava", "ancoras": ["tabela:AD_MODULO"]},
    ],
    "ligacoes": [{"de": "m1", "para": "m2"}, {"de": "m2", "para": "m3"}],
}


METADATA_CAMPO_NATIVO = """<?xml version="1.0" encoding="UTF-8"?>
<metadata><instances>
  <instance name="Parceiro" isUpdate="true">
    <instanceDescription><![CDATA[Parceiros]]></instanceDescription>
    <tableInfo name="TGFPAR"><primaryKey><CODPARC /></primaryKey></tableInfo>
    <fields>
      <field name="AD_SITUACAO" dataType="S" allowNull="S"><description><![CDATA[Situação interna]]></description></field>
    </fields>
  </instance>
</instances></metadata>
"""


def escrever_zip(raiz, caminho, conteudos):
    destino = os.path.join(raiz, *caminho.split("/"))
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with zipfile.ZipFile(destino, "w") as z:
        for nome, texto in conteudos.items():
            z.writestr(nome, texto.encode("utf-8"))


def montar_modulo_java(raiz):
    for caminho, texto in FONTES_MODULO.items():
        gravar(raiz, PACOTE_MODULO + caminho, texto)
    gravar(raiz, "Java/resources/sql/itens.sql", "-- Itens do modulo.\nSELECT I.CODPROD FROM AD_MODULO M JOIN TGFPRO I ON 1 = 1", "utf-8")
    gravar(raiz, "Objetos de Banco/STP_GERA_ITENS.sql",
           "-- Gera os itens.\nCREATE OR REPLACE PROCEDURE STP_GERA_ITENS AS BEGIN UPDATE AD_MODULO SET ID = ID; END;", "utf-8")
    gravar(raiz, "Objetos de Banco/TRG_MODULO.sql",
           "CREATE OR REPLACE TRIGGER TRG_MODULO BEFORE UPDATE ON AD_MODULO BEGIN NULL; END;", "utf-8")
    gravar(raiz, PACOTE_MODULO + "resources/sql/cria.sql",
           "-- View dos itens.\nCREATE OR REPLACE VIEW VW_ITENS AS SELECT M.ID FROM AD_MODULO M", "utf-8")     # resources dentro do pacote
    gravar(raiz, "Telas Adicionais/situacao/Metadados_TGFPAR_campos.zip", "", "utf-8")
    with zipfile.ZipFile(os.path.join(raiz, "Telas Adicionais", "situacao", "Metadados_TGFPAR_campos.zip"), "w") as z:
        z.writestr("metadata.xml", METADATA_CAMPO_NATIVO.encode("utf-8"))
    html5 = "Dashboards/html5/"
    gravar(raiz, html5 + "dash-x/model_XML_Oracle.xml", '<gadget><level id="l"><html5component id="h" entryPoint="painel.jsp"/></level></gadget>', "utf-8")
    gravar(raiz, html5 + "dash-x/painel.jsp", "<html><title>Painel do Módulo</title>SELECT 1 FROM AD_MODULO M JOIN TGFPRO I ON 1 = 1</html>", "utf-8")
    escrever_zip(raiz, html5 + "dash-x/painel.zip", {"painel.jsp": "<html><title>Painel do Módulo</title>SELECT 1 FROM AD_MODULO M JOIN TGFPRO I ON 1 = 1</html>"})
    gravar(raiz, html5 + "diverge/outro.jsp", "<html><title>Outro</title>versao nova</html>", "utf-8")
    escrever_zip(raiz, html5 + "diverge/outro.zip", {"outro.jsp": "<html><title>Outro</title>versao velha</html>"})
    escrever_zip(raiz, html5 + "so-zip/pacote.zip", {"pacote.jsp": "<html><title>Só no zip</title>FROM TGFITE</html>"})
    gravar(raiz, html5 + "antigo_old/index.html", "<html><title>Legado</title></html>", "utf-8")
    gravar(raiz, "Relatorios/vendas/venda.jrxml", RELATORIO_PEDIDO.replace("MC_PEDIDO", "AD_MODULO"), "utf-8")
    destino = os.path.join(raiz, "Telas Adicionais", "Metadados_AD_MODULO.zip")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with zipfile.ZipFile(destino, "w") as z:
        z.writestr("metadata.xml", METADATA_MODULO.encode("iso-8859-1"))
        z.writestr("abc123/MODULO-1.0.0.JAR", b"PK-nao-e-para-abrir")             # o JAR que vai junto não é lido


def testar_modulo_java(tmp):
    """Módulo Java: tabelas e telas do metadata.xml, botões e eventos pela interface, scripts de banco e SQL de resources."""
    raiz = os.path.join(tmp, "modulo_real")
    montar_modulo_java(raiz)
    assert extrair.detectar_tipo(raiz) == "modulo-java"
    mapa = extrair.montar(raiz)
    nos = nos_do(mapa)
    assert mapa["meta"]["tipoDeProjeto"] == "modulo-java"
    tabela = nos["tabela:AD_MODULO"]
    assert (tabela["descricao"], tabela["chave"], len(tabela["campos"])) == ("Cadastro do módulo", ["ID"], 2), tabela
    codprod = next(c for c in tabela["campos"] if c["nome"] == "CODPROD")
    assert codprod["aba"] == "__main" and codprod["somenteLeitura"] and not codprod["obrigatorio"]
    assert next(c for c in tabela["campos"] if c["nome"] == "ID")["obrigatorio"]
    cadastro = nos["cadastro:AD_MODULO"]
    assert cadastro["pasta"] == "Minha Pasta" and cadastro["observacao"].startswith("Tela do módulo") and cadastro["descricao"] == "Cadastro do módulo"
    assert aresta(mapa, "cadastro:AD_MODULO", "tabela:AD_MODULO", "mostra")
    assert aresta(mapa, "tabela:AD_MODULO", "tabela:TGFPRO", "relaciona") and nos["tabela:TGFPRO"]["tipo"] == "externa"
    pacote = "br.com.exemplo.dstech.demanda."
    acao, evento = nos["classe:" + pacote + "actionbutton.GerarAction"], nos["classe:" + pacote + "event.BloquearEvent"]
    assert acao["botao"] and acao["descricao"] == "Gerar itens" and acao["entidade"] == "AD_MODULO" and acao["grupo"] == "demanda", acao
    assert acao["anotacoes"][0]["rotulo"] == "Botão de ação" and acao["registrado"]
    assert evento["anotacoes"][0]["rotulo"] == "Evento programável: beforeUpdate", evento["anotacoes"]
    assert evento["anotacoes"][0]["instanceNames"] == ["AD_MODULO"] and evento["descricao"] == "BLOQUEAR EDICAO"
    assert evento["mensagens"] == ["Registro processado não pode ser alterado."]
    assert aresta(mapa, acao["id"], "tabela:AD_MODULO", "observa") and aresta(mapa, evento["id"], "tabela:AD_MODULO", "observa")
    assert aresta(mapa, "cadastro:AD_MODULO", acao["id"], "aciona")
    repositorio = "classe:" + pacote + "repository.ModuloRepository"
    assert aresta(mapa, repositorio, "tabela:TGFDTP", "acessa", "PrevisaoEntrega"), "Javadoc da constante liga a instância à tabela"
    assert "tabela:AD_LIBERA" not in nos, "nome de parâmetro lido por MGECoreParameter não é tabela"
    proc, gatilho, sql = nos["objeto:STP_GERA_ITENS"], nos["objeto:TRG_MODULO"], nos["objeto:sql/itens.sql"]
    assert (proc["tipoObjeto"], proc["origem"], proc["tabelas"]) == ("PROCEDURE", "script", ["tabela:AD_MODULO"]), proc
    assert (gatilho["tipoObjeto"], gatilho["tabela"]) == ("TRIGGER", "AD_MODULO") and aresta(mapa, "objeto:TRG_MODULO", "tabela:AD_MODULO", "sobre")
    assert aresta(mapa, repositorio, "objeto:STP_GERA_ITENS", "executa") and aresta(mapa, repositorio, "objeto:sql/itens.sql", "executa")
    assert sql["tabelas"] == ["tabela:AD_MODULO", "tabela:TGFPRO"]
    assert not any("PK-nao-e-para-abrir" in str(n) for n in mapa["nos"]), "o JAR do zip não é lido"

    # "Configuracao no Sankhya" do Javadoc: onde está configurado, tipo, descrição sugerida e parâmetros do botão
    substituir = nos["classe:" + pacote + "actionbutton.SubstituirAction"]
    assert substituir["descricao"] == "Substituir tudo", "sem registro, vale a Descricao sugerida do Javadoc"
    assert substituir["configuracao"]["entidadeTexto"] == "ItemNota (tela TGFITE)" and substituir["configuracao"]["tipo"] == "Acao de Rotina Java"
    assert substituir["configuracao"]["parametros"] == [{"nome": "DTDE", "texto": "De qual data?"}, {"nome": "DTPARA", "texto": "Para qual data?"}]
    assert aresta(mapa, substituir["id"], "tabela:TGFITE", "observa"), "(tela TGFITE) no Javadoc liga a entidade à tabela"
    assert acao["descricao"] == "Gerar itens" and acao["configuracao"]["entidadeTexto"] == "AD_MODULO", "o texto cadastrado vence a sugerida"
    assert evento["configuracao"]["tipo"] == "Evento Programavel (Before Update)", evento["configuracao"]
    # .sql da pasta resources do pacote que cria objeto de banco: chamado pelo nome da view
    cria = nos["objeto:sql/cria.sql"]
    assert cria["cria"] == [{"tipo": "VIEW", "nome": "VW_ITENS"}] and cria["tabelas"] == ["tabela:AD_MODULO"], cria
    assert aresta(mapa, repositorio, "objeto:sql/cria.sql", "executa"), "view criada por .sql de resources, chamada pelo nome"

    # campo adicional: AD_ no campo de tabela nativa (metadata.xml) ou só citado no código; AD_ de tabela do projeto não é campo
    assert nos["tabela:TGFPAR"]["tipo"] == "nativa" and nos["tabela:AD_MODULO"]["tipo"] == "tabela"
    definido, so_codigo = nos["campo:TGFPAR.AD_SITUACAO"], nos["campo:AD_OBSERVACAO"]
    assert (definido["entidade"], definido["origem"], definido["descricao"]) == ("TGFPAR", "metadados", "Situação interna"), definido
    assert (so_codigo["entidade"], so_codigo["origem"]) == ("", "codigo") and "campo:AD_MODULO" not in nos
    assert aresta(mapa, repositorio, "campo:TGFPAR.AD_SITUACAO", "acessa", "AD_SITUACAO"), "o código liga o literal ao campo definido"
    assert aresta(mapa, repositorio, "campo:AD_OBSERVACAO", "acessa", "AD_OBSERVACAO") and "tabela:AD_OBSERVACAO" not in nos
    # dashboards e relatórios: zip igual ao avulso conta um, zip divergente avisa, só zip lê de dentro, `_old` é ignorado
    dashboards = {n["nome"]: n for n in mapa["nos"] if n["id"].startswith("dashboard:")}
    assert sorted(dashboards) == ["Outro", "Painel do Módulo", "Só no zip"], sorted(dashboards)
    painel = dashboards["Painel do Módulo"]
    assert painel["formato"] == "jsp" and painel["pacote"].endswith("painel.zip") and not painel["avisos"], painel
    assert painel["tabelas"] == ["tabela:AD_MODULO", "tabela:TGFPRO"] and aresta(mapa, painel["id"], "tabela:AD_MODULO", "toca")
    assert "divergem" in dashboards["Outro"]["avisos"][0] and "versao nova" not in str(dashboards["Outro"])
    assert dashboards["Só no zip"]["arquivos"][0].endswith("pacote.zip!pacote.jsp") and dashboards["Só no zip"]["tabelas"] == ["tabela:TGFITE"]
    relatorio = nos["relatorio:relatorio_pedido"]
    assert relatorio["formato"] == "jrxml" and relatorio["tabelas"] == ["tabela:AD_MODULO", "tabela:TGFPAR"], relatorio
    assert mapa["estatisticas"]["dashboards"] == 3 and mapa["estatisticas"]["relatorios"] == 1

    # processo, escopo, rastreio e aviso de defasagem sobre o mapa do Módulo Java
    resolvido = gerar_html.resolver_processo(mapa, PROCESSO_MODULO)
    assert resolvido["grupo"] == "demanda"
    escopo = set(resolvido["escopo"])
    assert {"campo:TGFPAR.AD_SITUACAO", "campo:AD_OBSERVACAO", painel["id"], relatorio["id"]} <= escopo, "campo usado e consulta sobre tabela própria entram no escopo"
    assert dashboards["Outro"]["id"] not in escopo, "dashboard que não toca tabela da rotina fica de fora"
    assert {"cadastro:AD_MODULO", "objeto:STP_GERA_ITENS", "objeto:sql/itens.sql", "tabela:AD_MODULO", "tabela:TGFDTP", acao["id"], evento["id"], "objeto:TRG_MODULO"} <= escopo, escopo
    arquivos = [PACOTE_MODULO + "actionbutton/GerarAction.java", PACOTE_MODULO + "enums/AdicionalEntityNames.java", "README.md"]
    assert afetadas.afetadas(mapa, PROCESSO_MODULO, arquivos)["arquivos"][0] == arquivos[0]
    r = rascunho.montar_rascunho(mapa, "cadastro:AD_MODULO")
    assert any(n["titulo"] == "Aciona Gerar itens" and n["ancoras"] == ["cadastro:AD_MODULO"] for n in r["nos"]), [n["titulo"] for n in r["nos"]]
    assert any(n["ancoras"] == ["botao:GerarAction"] for n in r["nos"])

    # linha de comando e HTML (sem tela HTML5: o cadastro é a tela)
    mapa_json, processo_json, saida = (os.path.join(tmp, n) for n in ("mapa_modulo.json", "processo_modulo.json", "modulo.html"))
    r = subprocess.run([sys.executable, os.path.join(AQUI, "extrair.py"), raiz, mapa_json], capture_output=True)
    assert r.returncode == 0, r.stderr
    with open(processo_json, "w", encoding="utf-8") as f:
        json.dump(PROCESSO_MODULO, f, ensure_ascii=False)
    r = subprocess.run([sys.executable, os.path.join(AQUI, "gerar_html.py"), mapa_json, processo_json, saida], capture_output=True)
    assert r.returncode == 0, r.stderr
    html = open(saida, encoding="utf-8").read()
    assert '"tipoDeProjeto": "modulo-java"' in html and "Banco (Objetos de Banco)" in html and "da customização" in html
    return saida


SECOES_BASE = {"Processo", "Tabelas", "Telas e serviços", "Objetos", "Regras"}


def testar_no_navegador(html_addon, html_modulo):
    """Percorre a interface de cada HTML em um navegador sem janela (pula se não houver Chrome ou Edge): as seções
    opcionais só existem com itens, e o tour passa por cada seção que existe."""
    if smoke_navegador.achar_navegador() is None:
        print("aviso: sem navegador instalado, percurso da interface não executado")
        return
    esperadas = {html_addon: SECOES_BASE | {"Dashboards", "Relatórios"},
                 html_modulo: SECOES_BASE | {"Campos adicionais", "Dashboards", "Relatórios"}}
    for html, secoes in esperadas.items():
        r = smoke_navegador.executar(html)
        assert not r["erros"] and r["painelAbriu"] and r["etapasDoTour"] >= 10 and set(r["secoes"]) == secoes, (html, r)
        for secao in secoes - SECOES_BASE:
            assert any(secao in titulo for titulo in r["titulosDoTour"]), (secao, r["titulosDoTour"])


def testar_deteccao_do_tipo(tmp):
    """Addon segue; Módulo Java e projeto sem sinal param o extrator com mensagem e código próprios."""
    def projeto(nome, arquivos):
        raiz = os.path.join(tmp, nome)
        for caminho, texto in arquivos.items():
            gravar(raiz, caminho, texto, "utf-8")
        return raiz

    modulo = projeto("modulo", {"Java/src/br/com/sankhya/customizacao/x/event/XEvento.java":
                                "package a; public class XEvento implements EventoProgramavelJava { }"})
    por_pasta = projeto("modulo2", {"Telas Adicionais/x/leia.txt": "x"})
    addon_sem_classes = projeto("addon", {"datadictionary/menu.xml": MENU})
    vazio = projeto("vazio", {"README.md": "x", "src/Outra.java": "package a; public class Outra { }"})
    assert [extrair.detectar_tipo(r) for r in (modulo, por_pasta, addon_sem_classes, vazio)] ==         ["modulo-java", "modulo-java", "addon", "desconhecido"]
    r = subprocess.run([sys.executable, os.path.join(AQUI, "extrair.py"), vazio, os.path.join(tmp, "x.json")], capture_output=True)
    assert r.returncode == 3 and "não reconhecido" in r.stderr.decode("utf-8", "replace"), (r.returncode, r.stderr)
    assert not os.path.exists(os.path.join(tmp, "x.json")), "mapa não deve sair de projeto sem tipo reconhecido"


def testar_readme():
    """Bloco do README: criado uma vez, linha por rotina atualizada sem duplicar, texto do usuário preservado."""
    original = "# Projeto\n\nTexto do time.\n"
    um = registrar_readme.registrar(original, {"titulo": "Pedido por arquivo", "revisadoPor": "Ana"},
                                    "docs\\arquitetura-pedido.html", date(2026, 12, 2))
    assert um.startswith(original.rstrip("\n")) and um.count(registrar_readme.INICIO) == 1
    assert "| Pedido por arquivo | `docs/arquitetura-pedido.html` | 02/12/2026 | Ana |" in um
    dois = registrar_readme.registrar(um, {"titulo": "Baixa | de estoque"}, "docs/arquitetura-estoque.html", date(2026, 12, 3))
    assert dois.count(registrar_readme.INICIO) == 1 and dois.count("`docs/arquitetura-") == 2
    assert "Baixa / de estoque" in dois and "rascunho, ainda sem revisão" in dois and "Texto do time." in dois
    novo = registrar_readme.registrar(dois, {"titulo": "Pedido por arquivo", "revisadoPor": "Bia"},
                                      "docs/arquitetura-pedido.html", date(2026, 12, 5))
    assert novo.count("arquitetura-pedido.html") == 1 and "Bia" in novo and "Ana" not in novo
    assert "arquitetura-estoque.html" in novo


def testar_indice_do_readme(tmp):
    """Índice do README: sem documento não cobra; com documento exige registro e hash; regerar invalida; refazer não duplica."""
    raiz = os.path.join(tmp, "indice")
    os.makedirs(os.path.join(raiz, "docs", "arquitetura"))
    escrever = lambda rel, texto: open(os.path.join(raiz, *rel.split("/")), "w", encoding="utf-8").write(texto)
    assert readme_indice.motivos_de_defasagem(raiz) == [], "sem documento não há o que indexar"

    escrever("docs/arquitetura/arquitetura-pedido.html", "<html>v1</html>")
    assert "README.md não existe" in readme_indice.motivos_de_defasagem(raiz)[0]
    assert readme_indice.atualizar(raiz) is None, "sem --criar não cria README"
    caminho = readme_indice.atualizar(raiz, criar=True)
    texto = open(caminho, encoding="utf-8").read()
    assert "pendente: rodar a skill `sankhya-doc-entrega`" in texto and "`docs/arquitetura/arquitetura-pedido.html`" in texto
    assert readme_indice.motivos_de_defasagem(raiz) == [], "recém-atualizado está em dia"

    escrever("docs/arquitetura/arquitetura-pedido.html", "<html>v2</html>")
    assert "regerado" in readme_indice.motivos_de_defasagem(raiz)[0], "documento regerado invalida o hash"
    readme_indice.atualizar(raiz)
    assert readme_indice.motivos_de_defasagem(raiz) == []

    os.makedirs(os.path.join(raiz, "Documentacao"))
    escrever("Documentacao/Entrega - Pedido.html", "<html>entrega</html>")
    os.makedirs(os.path.join(raiz, ".claude", "worktrees", "x", "docs", "arquitetura"))
    escrever(".claude/worktrees/x/docs/arquitetura/arquitetura-copia.html", "<html>cópia</html>")
    assert any("Entrega" in m for m in readme_indice.motivos_de_defasagem(raiz)), "documento novo exige registro"
    readme_indice.atualizar(raiz)
    final = open(caminho, encoding="utf-8").read()
    assert final.count(readme_indice.INICIO) == 1 and "`Documentacao/Entrega - Pedido.html`" in final
    assert "arquitetura-copia" not in final, "cópia em .claude/ não entra"
    assert readme_indice.motivos_de_defasagem(raiz) == []

    # com o bloco de arquitetura do registrar_readme, o índice aponta para a seção em vez de repetir a linha
    registrado = registrar_readme.registrar(final, {"titulo": "Pedido"}, "docs/arquitetura/arquitetura-pedido.html", date(2026, 12, 4))
    assert "ver a seção" in readme_indice.aplicar_bloco(registrado, readme_indice.descobrir(raiz))
    r = subprocess.run([sys.executable, os.path.join(AQUI, "readme_indice.py"), "verificar", raiz], capture_output=True)
    assert r.returncode == 0, r.stdout
    escrever("Documentacao/Entrega - Pedido.html", "<html>entrega v2</html>")
    r = subprocess.run([sys.executable, os.path.join(AQUI, "readme_indice.py"), "verificar", raiz], capture_output=True)
    assert r.returncode == 1 and r.stdout, "CLI sai com 1 e lista os motivos"


def testar_inventario_do_addon(mapa):
    """Addon: só o campo com o prefixo do addon (MC_) é adicional; dashboard xml com jsp citado; relatório; cópias ignoradas."""
    nos = nos_do(mapa)
    campos = sorted(n["id"] for n in mapa["nos"] if n["id"].startswith("campo:"))
    assert campos == ["campo:TGFCAB.MC_PEDIDOORIGEM"], campos
    assert nos["campo:TGFCAB.MC_PEDIDOORIGEM"]["origem"] == "dicionario"
    dashboards = [n for n in mapa["nos"] if n["id"].startswith("dashboard:")]
    assert [d["id"] for d in dashboards] == ["dashboard:Painel de Pedidos"], "a cópia em .claude e o jsp citado não contam"
    assert dashboards[0]["formato"] == "xml" and dashboards[0]["descricao"] == "Pedidos"
    assert dashboards[0]["tabelas"] == ["tabela:MC_PEDIDO", "tabela:TGFPRO"], dashboards[0]
    relatorio = nos["relatorio:relatorio_pedido"]
    assert relatorio["tabelas"] == ["tabela:MC_PEDIDO", "tabela:TGFPAR"] and relatorio["arquivos"] == ["reports/pedido/pedido.jrxml"]


def testar_html(raiz, tmp):
    mapa_json, processo_json, saida = (os.path.join(tmp, n) for n in ("mapa.json", "processo.json", "saida.html"))
    r = subprocess.run([sys.executable, os.path.join(AQUI, "extrair.py"), raiz, mapa_json],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and json.loads(r.stdout)["servicos"] == 2, r.stderr
    with open(processo_json, "w", encoding="utf-8") as f:
        json.dump(PROCESSO, f, ensure_ascii=False)
    r = subprocess.run([sys.executable, os.path.join(AQUI, "gerar_html.py"), mapa_json, processo_json, saida],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    html = open(saida, encoding="utf-8").read()
    assert not re.findall(r"/\*__\w+__\*/", html), "marcador não substituído"
    assert "#212F41" in html and "#00D666" in html and "<svg" in html, "identidade visual ausente"
    # tour: botão presente, roteiro só cita seções que existem e a ordem leva ao menu antes de cada seção
    assert 'id="tourBtn"' in html and "ETAPAS_DO_TOUR" in html, "tour ausente"
    secoes = set(re.findall(r"\['(\w+)', '[^']+'\]", re.search(r"const SECOES_POSSIVEIS = \[(.*?)\];", html, re.S).group(1)))
    roteiro = html.split("const ETAPAS_DO_TOUR = [", 1)[1].split("];", 1)[0]
    assert set(re.findall(r"secao: '(\w+)'", roteiro)) <= secoes and set(re.findall(r'data-s="(\w+)"', roteiro)) <= secoes, "tour cita seção inexistente"
    assert secoes <= set(re.findall(r"secao: '(\w+)'", roteiro)), "seção sem etapa no tour"
    assert not [t for t in re.findall(r"(?:texto|titulo): '([^']*)'", roteiro) if ";" in t], "ponto e vírgula em texto do tour (só com tópicos)"
    assert 'class="logo"' in html and 'class="logo-dstech"' in html, "os dois logos (Sankhya e DSTech) na barra lateral"
    corpo = re.search(r'<script type="application/json" id="dados">(.*?)</script>', html, re.S).group(1)
    dados = json.loads(corpo)
    assert len(dados["processo"]["nos"]) == 3 and any(e["nome"] == "MC_PEDIDO" for e in dados["entidades"])
    assert 'data-tema="claro"' in html and 'id="tema"' in html and "'escuro'" in html, "alternância de tema ausente"
    assert not re.search(r'(fill|stroke)="#', html.split("</script>", 2)[-1]), "cor chumbada no SVG do script"
    assert "</script" not in corpo, "JSON fecharia o bloco de script"

    # processo que cita o que não existe: o HTML não sai
    with open(processo_json, "w", encoding="utf-8") as f:
        json.dump(dict(PROCESSO, nos=[dict(PROCESSO["nos"][0], ancoras=["tela:Nada"])]), f)
    r = subprocess.run([sys.executable, os.path.join(AQUI, "gerar_html.py"), mapa_json, processo_json,
                        os.path.join(tmp, "nao.html")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode != 0 and "tela:Nada" in r.stderr and not os.path.exists(os.path.join(tmp, "nao.html"))


def main():
    tmp = tempfile.mkdtemp(prefix="arquitetura-")
    try:
        raiz = os.path.join(tmp, "addon")
        montar_projeto(raiz)
        mapa = testar_extrator(raiz)
        testar_inventario_do_addon(mapa)
        testar_processo(mapa)
        testar_escopo(mapa)
        testar_readme()
        testar_indice_do_readme(tmp)
        testar_afetadas(mapa)
        testar_deteccao_do_tipo(tmp)
        html_modulo = testar_modulo_java(tmp)
        testar_modo_tolerante(mapa, tmp)
        testar_html(raiz, tmp)
        testar_no_navegador(os.path.join(tmp, "saida.html"), html_modulo)
        print("OK — extrator, âncoras do processo, HTML e interface validados.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
