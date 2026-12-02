"""Auto-teste do rascunho, da pasta versionada do documento e dos importadores.

Executar: python scripts/test_importadores.py
Complementa o test_geracao.py (geradores, versao e evidencias). Sem framework.
"""

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

import _comum
import _markdown
from test_geracao import EXEMPLO, PNG_1X1, executar, gerar

SEM_WORD = dict(os.environ, DOC_ENTREGA_SEM_WORD="1")


def rodar(script, *args):
    """Executa um script da skill e devolve (codigo, stdout, stderr)."""
    r = subprocess.run([sys.executable, os.path.join(AQUI, script), *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=SEM_WORD)
    return r.returncode, r.stdout, r.stderr


def gravar(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        if isinstance(dados, str):
            f.write(dados)
        else:
            json.dump(dados, f, ensure_ascii=False, indent=2)


def ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return f.read()


# ── Validacao do checklist ─────────────────────────────────────────

def testar_tipos_do_checklist(tmp):
    alvo = os.path.join(tmp, "tipos", "Doc", "Entrega - T.html")

    ruim = dict(EXEMPLO, checklist_deploy={"pos_deploy": [{"tipo": "inventado", "nome": "x"}]})
    saida = executar("gerar_html.py", ruim, alvo)
    assert saida.returncode != 0 and "inventado" in saida.stderr, "tipo desconhecido aceito"

    sem_rotulo = dict(EXEMPLO, checklist_deploy={"pos_deploy": [{"tipo": "outro", "nome": "x"}]})
    saida = executar("gerar_html.py", sem_rotulo, alvo)
    assert saida.returncode != 0 and "rotulo" in saida.stderr, '"outro" sem rotulo aceito'

    bom = dict(EXEMPLO, checklist_deploy={"pos_deploy": [
        {"tipo": "outro", "rotulo": "Treinamento", "nome": "Treinar a equipe"},
        {"tipo": "passo_manual", "nome": "Criar a aba", "onde": "Produtos > Configuração da Tela",
         "descricao": "Arrastar os campos.", "observacao": "Origem: D7"}]})
    gerar("gerar_html.py", bom, alvo)
    html = ler(alvo)
    for trecho in ("Passo manual", "Onde fazer: Produtos &gt; Configuração da Tela",
                   "Treinamento", "Treinar a equipe"):
        assert trecho in html, "item do checklist nao renderizado: %s" % trecho


# ── Rascunho e versao ──────────────────────────────────────────────

def testar_rascunho(tmp):
    pasta = os.path.join(tmp, "rasc", "Doc")
    alvo = os.path.join(pasta, "Entrega - R.html")

    r1 = gerar("gerar_html.py", dict(EXEMPLO, rascunho=True), alvo)
    r2 = gerar("gerar_html.py", dict(EXEMPLO, rascunho=True), alvo)
    assert r1["versao"] == r2["versao"] == "rascunho" and r2["backup"] is None, (r1, r2)
    assert not os.path.exists(os.path.join(pasta, _comum.HISTORICO)), "rascunho gravou historico"
    assert [f for f in os.listdir(pasta) if f.endswith(".html")] == ["Entrega - R.html"], \
        "rascunho gerou backup"
    html = ler(alvo)
    assert 'name="doc-versao" content="rascunho"' in html and "Rascunho" in html

    # A primeira entrega depois do rascunho e a 1.0, sem backup do rascunho.
    final = gerar("gerar_html.py", EXEMPLO, alvo)
    assert final["versao"] == "1.0" and final["backup"] is None, final
    assert 'content="1.0"' in ler(alvo) and "Rascunho" not in ler(alvo).split("<script>")[0]

    # Depois de entregue, rascunho nao pode sobrescrever a versao do cliente.
    saida = executar("gerar_html.py", dict(EXEMPLO, rascunho=True), alvo)
    assert saida.returncode != 0 and "entregue" in saida.stderr, "rascunho sobrescreveu versao"
    assert gerar("gerar_html.py", EXEMPLO, alvo)["versao"] == "1.1"

    # Mesmo comportamento no DOCX.
    from docx import Document
    alvo_dx = os.path.join(tmp, "rasc", "Doc", "Entrega - R.docx")
    assert gerar("gerar_docx.py", dict(EXEMPLO, rascunho=True), alvo_dx)["versao"] == "rascunho"
    assert Document(alvo_dx).core_properties.version == "rascunho"
    assert gerar("gerar_docx.py", EXEMPLO, alvo_dx)["versao"] == "1.0"


def testar_classes_e_marcados(tmp):
    from docx import Document
    func = dict(EXEMPLO["funcionalidades"][0], classes=["ModelCodeController", "ImportadorModelCode"])
    dados = dict(EXEMPLO, funcionalidades=[func],
                 checklist_deploy=dict(EXEMPLO["checklist_deploy"], marcados=["AD_PESAGEM"]))
    alvo = os.path.join(tmp, "cls", "Doc", "Entrega - C.html")
    gerar("gerar_html.py", dados, alvo)
    html = ler(alvo)
    assert "Classes envolvidas" in html and "ImportadorModelCode" in html, "classes ausentes"
    assert html.count('checked="checked"') == 1, "item marcado nao veio marcado"

    alvo_dx = os.path.join(tmp, "cls", "Doc", "Entrega - C.docx")
    gerar("gerar_docx.py", dados, alvo_dx)
    doc = Document(alvo_dx)
    assert "Classes envolvidas" in "\n".join(p.text for p in doc.paragraphs)
    celulas = [c.text for t in doc.tables for r in t.rows for c in r.cells]
    assert "(X)" in celulas and "( )" in celulas, "marcacao do checklist no DOCX"


def testar_arquivo_aberto(tmp):
    arquivo = os.path.join(tmp, "bloqueado.docx")
    gravar(arquivo, "x")
    _comum.exigir_arquivo_fechado(arquivo)                       # livre: nao faz nada
    _comum.exigir_arquivo_fechado(os.path.join(tmp, "nao-existe.docx"))
    with mock.patch("builtins.open", side_effect=PermissionError):
        try:
            _comum.exigir_arquivo_fechado(arquivo)
        except SystemExit as e:
            assert "Feche o arquivo" in str(e.code) and "Word" in str(e.code), e.code
        else:
            raise AssertionError("arquivo aberto nao foi detectado")


# ── Pasta do documento ─────────────────────────────────────────────

def pasta_do_documento(tmp, nome):
    pasta = os.path.join(tmp, nome, "docs", "entrega", "rotina-x")
    saida = os.path.join(tmp, nome, "Documentacao", "Entrega - Rotina X.html")
    gravar(os.path.join(pasta, "metadados.json"), {
        "parceiro": "Cliente", "nome_customizacao": "Rotina X",
        "arquivo_saida": saida,
        "pasta_evidencias": os.path.join(tmp, nome, "Documentacao", "evidencias"),
        "checklist_deploy": {"pos_deploy": [{"tipo": "jar", "arquivo": "x-1.0.0.jar"}]}})
    for fase, titulo in (("F1", "Importar"), ("F2", "Conferir"), ("F10", "Liberar")):
        gravar(os.path.join(pasta, "fases", fase + ".json"), {
            "funcionalidades": [{"titulo": titulo, "tipo": "servico", "passos": ["Fazer."],
                                 "testes": [{"nome": titulo + " 1", "esperado": "ok"},
                                            {"nome": titulo + " 2", "esperado": "ok"}]}],
            "checklist_deploy": {"pos_deploy": [{"tipo": "jar", "arquivo": "x-1.0.0.jar"},
                                                {"tipo": "passo_manual", "nome": "Passo " + fase}]},
            "limitacoes_gerais": ["Vale so para a base de teste."],
            "observacoes": "Nota da " + fase})
    return pasta, saida


def testar_montar_dados(tmp):
    pasta, _ = pasta_do_documento(tmp, "montar")
    sys.path.insert(0, AQUI)
    import montar_dados
    dados = montar_dados.montar(pasta)
    assert [f["titulo"] for f in dados["funcionalidades"]] == ["Importar", "Conferir", "Liberar"], \
        "ordem natural das fases (F2 antes de F10)"
    assert [i.get("nome") or i.get("arquivo") for i in dados["checklist_deploy"]["pos_deploy"]] == \
        ["x-1.0.0.jar", "Passo F1", "Passo F2", "Passo F10"], "checklist deve juntar sem repetir"
    assert dados["limitacoes_gerais"] == ["Vale so para a base de teste."]
    assert dados["observacoes"].splitlines() == ["Nota da F1", "Nota da F2", "Nota da F10"]
    assert dados["funcionalidades"][1]["_origem"]["indice"] == 0

    # ordem_fases manda sobre a ordem natural
    meta = os.path.join(pasta, "metadados.json")
    gravar(meta, dict(json.loads(ler(meta)), ordem_fases=["F10"]))
    assert montar_dados.montar(pasta)["funcionalidades"][0]["titulo"] == "Liberar"
    gravar(meta, {k: v for k, v in json.loads(ler(meta)).items() if k != "ordem_fases"})

    saida = os.path.join(tmp, "montar", "dados.json")
    codigo, _out, err = rodar("montar_dados.py", pasta, saida, "--rascunho")
    assert codigo == 0, err
    assert json.loads(ler(saida))["rascunho"] is True


def testar_continuar_do_html(tmp):
    """Fase 2 parte do HTML exportado da fase 1: o que foi feito no navegador permanece."""
    pasta, alvo = pasta_do_documento(tmp, "estado")
    dados_json = os.path.join(tmp, "estado", "dados.json")

    def gerar_rascunho():
        codigo, _o, err = rodar("montar_dados.py", pasta, dados_json, "--rascunho")
        assert codigo == 0, err
        codigo, saida, err = rodar("gerar_html.py", dados_json)
        assert codigo == 0, err

    gerar_rascunho()
    html = ler(alvo)
    assert "hom-fc1-1" in html and "hom-fc3-2" in html

    # O que a pessoa faz no navegador: aprova o teste 1, anexa uma imagem com legenda
    # e marca o primeiro item do checklist; depois exporta e substitui o arquivo.
    png = base64.b64encode(PNG_1X1).decode("ascii")
    inicio = html.index('id="hom-fc1-1"')
    html = html[:inicio] + html[inicio:].replace("status-btn pendente", "status-btn aprovado", 1)
    galeria = ('<div class="evidence-gallery"><div class="evidence-item">'
               '<img src="data:image/png;base64,%s" title="a.png" alt="x">'
               '<button class="remove-img" type="button">✕</button>'
               '<input type="text" class="evidence-caption" value="Tela gravada &amp; ok — conferida">'
               '</div></div>' % png)
    html = html.replace('<div class="evidence-row">', galeria + '<div class="evidence-row">', 1)
    html = html.replace('id="ck1"', 'id="ck1" checked="checked"', 1)
    gravar(alvo, html)

    codigo, saida, err = rodar("importar_estado_html.py", pasta, alvo)
    assert codigo == 0, err
    resumo = json.loads(saida)
    assert resumo["imagens_gravadas"] == 1 and resumo["marcados"] == 1, resumo

    fase1 = json.loads(ler(os.path.join(pasta, "fases", "F1.json")))
    teste = fase1["funcionalidades"][0]["testes"][0]
    assert teste["status"] == "aprovado", teste
    assert teste["evidencias"][0]["legenda"] == "Tela gravada & ok, conferida", \
        "travessao da legenda nao normalizado: %r" % teste["evidencias"][0]["legenda"]
    pasta_ev = os.path.join(tmp, "estado", "Documentacao", "evidencias")
    assert os.path.exists(os.path.join(pasta_ev, teste["evidencias"][0]["arquivo"]))
    assert "marcados" in json.loads(ler(os.path.join(pasta, "metadados.json")))["checklist_deploy"]

    # Reimportar o mesmo HTML nao duplica nada.
    saida2 = json.loads(rodar("importar_estado_html.py", pasta, alvo)[1])
    assert saida2["imagens_gravadas"] == 0 and len(os.listdir(pasta_ev)) == 1, saida2

    # Fase nova entra no fim e o documento regerado continua do que foi feito.
    gravar(os.path.join(pasta, "fases", "F11.json"), {"funcionalidades": [
        {"titulo": "Nova", "tipo": "servico", "testes": [{"nome": "N", "esperado": "ok"}]}]})
    gerar_rascunho()
    html2 = ler(alvo)
    inicio = html2.index('id="hom-fc1-1"')
    assert "status-btn aprovado" in html2[inicio:inicio + 400], "status perdido na regeracao"
    assert "Tela gravada &amp; ok, conferida" in html2, "legenda perdida"
    assert html2.count("data:image/png;base64,") == 1, "imagem perdida ou duplicada"
    assert 'id="ck1" checked="checked"' in html2, "checklist marcado perdido"
    assert "hom-fc4-1" in html2, "fase nova ausente"


# ── Importadores de Markdown ───────────────────────────────────────

PASSOS_MD = """# Passos manuais

Texto solto.

| # | Passo | Onde | Detalhe | Origem |
|---|---|---|---|---|
| 1 | Criar a aba `Informações do Produto` | Produtos > engrenagem | Arrastar os campos — salvar. | D7, D8 |
| 2 | **Cadastrar** a marca | Cadastro de marcas | | Ponto 1 |

| # | Passo | Quando |
|---|---|---|
| 3 | Liberar a tela | Antes do deploy |

| # | Decisão | Fase |
|---|---|---|
| D1 | Não é passo | F0 |
"""

PONTOS_MD = """| # | Ponto | Origem | Destino |
|---|---|---|---|
| 1 | Marca não existe. | F0 | Deploy oficial / consultor |
| 5 | Consultas de histórico: descrever **onde** consultar. | Decisão 29/10 | Documento de entrega |

| # | Ponto | Destino |
|---|---|---|
| 9 | Ponto com `KMBS_REVISADO` | Documento de entrega e consultor |
"""


def testar_importar_passos(tmp):
    import importar_passos
    pre, pos = importar_passos.importar_passos(PASSOS_MD)
    assert [i["nome"] for i in pre] == ["Liberar a tela"], pre
    assert [i["nome"] for i in pos] == ["Criar a aba Informações do Produto", "Cadastrar a marca"], pos
    primeiro = pos[0]
    assert primeiro["tipo"] == "passo_manual" and primeiro["onde"] == "Produtos > engrenagem"
    assert primeiro["descricao"] == "Arrastar os campos, salvar." and primeiro["observacao"] == "Origem: D7, D8", \
        "travessao ou origem nao tratados: %r" % primeiro
    assert "descricao" not in pos[1], "detalhe vazio nao deve virar campo"

    pontos = importar_passos.importar_pontos(PONTOS_MD)
    assert [p["numero"] for p in pontos] == ["5", "9"], pontos
    assert pontos[1]["texto"] == "Ponto com KMBS_REVISADO", "underline de identificador foi apagado"

    md = os.path.join(tmp, "passos.md")
    gravar(md, PASSOS_MD)
    codigo, saida, err = rodar("importar_passos.py", md)
    assert codigo == 0 and json.loads(saida)["pos_deploy"], err


INDEX_MD = """# Indice

| Funcionalidade | Fase vigente | Arquivo | Situação |
|---|---|---|---|
| Carga inicial | F11 | `F11.md` | Vigente |
| Calculo | F3 | `F3.md` | Sem tela |
"""

FASE_MD = """# Evidencias F11

| # | Funcionalidade | Passos | Esperado | Obtido | Status | Imagem |
|---|---|---|---|---|---|---|
| 1 | Carga inicial | Rodar o script | 20 linhas gravadas | 20 | OK | `F11-01-carga.jpg` |
| 2 | Carga inicial | Rodar de novo | Nada duplicado | 0 | Falhou | |
"""


def testar_importar_evidencias(tmp):
    import importar_evidencias
    pasta = os.path.join(tmp, "ev-md")
    gravar(os.path.join(pasta, "INDEX.md"), INDEX_MD)
    gravar(os.path.join(pasta, "F11.md"), FASE_MD)
    gravar(os.path.join(pasta, "F3.md"), "# F3\n\nSem tela: evidencia e o teste automatizado.\n")
    os.makedirs(os.path.join(pasta, "img"))

    r = importar_evidencias.importar(os.path.join(pasta, "INDEX.md"))
    assert [f["titulo"] for f in r["funcionalidades"]] == ["Carga inicial"], r
    testes = r["funcionalidades"][0]["testes"]
    assert [t["status"] for t in testes] == ["aprovado", "reprovado"], testes
    assert testes[0]["evidencias"] == [{"arquivo": "F11-01-carga.jpg", "legenda": "Rodar o script"}]
    assert any("F3.md" in a for a in r["avisos"]), "fase sem tabela de cenarios deve avisar"
    assert r["pasta_imagens"].endswith("img")


def testar_markdown_e_travessao():
    assert _comum.normalizar_travessao("A — B – C -- D") == "A, B, C, D"
    tabelas = _markdown.ler_tabelas("| A | B |\n|---|---|\n| 1 | x \\| y |\n\ntexto\n")
    assert tabelas[0]["cabecalho"] == ["a", "b"] and tabelas[0]["linhas"] == [["1", "x | y"]]
    assert _markdown.ler_tabelas("| so | linha |\n| 1 | 2 |\n") == [], "tabela sem separador"


def main():
    tmp = tempfile.mkdtemp(prefix="doc-entrega-imp-")
    try:
        testar_markdown_e_travessao()
        testar_arquivo_aberto(tmp)
        testar_tipos_do_checklist(tmp)
        testar_rascunho(tmp)
        testar_classes_e_marcados(tmp)
        testar_montar_dados(tmp)
        testar_continuar_do_html(tmp)
        testar_importar_passos(tmp)
        testar_importar_evidencias(tmp)
        print("OK — rascunho, pasta do documento e importadores validados.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
