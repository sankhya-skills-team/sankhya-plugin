"""Testes do montar_rdm.py e do validar_rdm.py. Rodar: python test_rdm.py"""

import copy
import datetime as dt
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from montar_rdm import gerar_html, montar  # noqa: E402
from validar_rdm import validar  # noqa: E402

with open(os.path.join(AQUI, os.pardir, "examples", "entrevista-exemplo.json"), encoding="utf-8") as f:
    EXEMPLO = json.load(f)
AGORA = dt.datetime(2026, 12, 15, 10, 0)


def plano(rdm, nome):
    return [(l[1], l[2], l[3]) for l in rdm["tabelas"][nome]]


def test_exemplo_reproduz_horarios_da_rdm_real():
    rdm = montar(EXEMPLO, AGORA)
    assert plano(rdm, "trabalho") == [
        ("09:30", "09:40", "Gerar backup: pacote da versão FLEX"),
        ("09:40", "09:45", "Parar a aplicação do Sankhya"),
        ("09:45", "09:55", "Iniciar a aplicação do Sankhya"),
        ("09:55", "10:05", "Publicar o add-on COTAÇÃO ANALITICA versão HTML5"),
        ("10:05", "10:15", "Executa importação da TSICFG dos usuários para a nova tela"),
        ("10:15", "10:25", "Conferir versão instalada e logs de inicialização"),
        ("10:25", "10:40", "Validar as funcionalidades alteradas e liberar para os usuários")]
    # retorno segue a mesma regra: aplicação no ar antes de republicar
    assert [t for _, _, t in plano(rdm, "retorno")][:3] == [
        "Parar a aplicação do Sankhya", "Iniciar a aplicação do Sankhya",
        "Republicar o add-on COTAÇÃO ANALITICA versão FLEX"]
    c = rdm["campos"]
    assert (c["durSem"], c["durCom"], c["indisp"]) == ("01:10", "01:45", "01:00")
    assert rdm["tabelas"]["validacao"][0][1:4] == [
        "09:30", "10:40", "Validar o funcionamento do add-on COTAÇÃO ANALITICA versão HTML5"]
    assert rdm["tabelas"]["trabalho"][1][4] == "MARIA SOUZA"


def test_montado_passa_na_validacao_e_avisa_passo_sem_reversao():
    r = validar(montar(EXEMPLO, AGORA))
    assert r["erros"] == []
    assert len(r["avisos"]) == 1 and "TSICFG" in r["avisos"][0]


def test_reversao_informada_entra_no_retorno_e_some_o_aviso():
    e = copy.deepcopy(EXEMPLO)
    e["passos_extras"][0]["reversao"] = "restaurar TSICFG do backup"
    rdm = montar(e, AGORA)
    assert any(l[3].startswith("Reverter: Executa importação") for l in rdm["tabelas"]["retorno"])
    assert validar(rdm) == {"erros": [], "avisos": []}


def test_publicar_com_aplicacao_parada_e_script_de_banco():
    e = copy.deepcopy(EXEMPLO)
    e.update(publicar_com_aplicacao_no_ar=False, script_banco=True, passos_extras=[])
    rdm = montar(e, AGORA)
    tarefas = [t for _, _, t in plano(rdm, "trabalho")]
    assert tarefas.index("Executar os scripts de banco e conferir objetos inválidos") < tarefas.index(
        "Publicar o add-on COTAÇÃO ANALITICA versão HTML5") < tarefas.index("Iniciar a aplicação do Sankhya")
    assert "objetos/dados de banco" in tarefas[0]
    assert validar(rdm)["erros"] == []


def test_versao_atual_que_volta_por_outro_procedimento():
    e = copy.deepcopy(EXEMPLO)
    e["retorno_versao_atual"] = {"tarefa": "Reativar a tela legada FLEX no menu", "minutos": 5}
    rdm = montar(e, AGORA)
    retorno = [t for _, _, t in plano(rdm, "retorno")]
    assert "Reativar a tela legada FLEX no menu" in retorno
    assert not any(t.startswith("Republicar") for t in retorno)
    assert rdm["tabelas"]["trabalho"][0][3] == "Gerar backup da versão FLEX"
    assert validar(rdm)["erros"] == []


def test_modulo_java_e_script_avulso():
    e = copy.deepcopy(EXEMPLO)
    e.update(tipo="modulo", passos_extras=[])
    tarefas = [t for _, _, t in plano(montar(e, AGORA), "trabalho")]
    assert "Importar o módulo Java COTAÇÃO ANALITICA versão HTML5 (JAR)" in tarefas

    e.update(tipo="script", para_aplicacao=False)
    rdm = montar(e, AGORA)
    tarefas = [t for _, _, t in plano(rdm, "trabalho")]
    assert not any("Publicar" in t or "Parar" in t for t in tarefas)
    assert rdm["campos"]["indisp"] == "00:00"
    assert validar(rdm)["erros"] == []


def test_validador_pega_os_erros_da_rdm_editada_a_mao():
    rdm = montar(EXEMPLO, AGORA)
    trab = rdm["tabelas"]["trabalho"]
    trab[2][2] = "10:00"                       # iniciar com 15 min, sem empurrar o resto
    rdm["campos"]["durSem"] = "01:05"
    rdm["tabelas"]["validacao"][0][2] = "11:25"
    erros = " | ".join(validar(rdm)["erros"])
    assert "sobreposição" in erros
    assert "Duração sem fallback" in erros
    assert "Validação da mudança" in erros
    assert "\"Iniciar\" dura 15 min no trabalho e 10 min no retorno" in erros


def test_html_embute_dados_logo_e_fundos():
    rdm = montar(EXEMPLO, AGORA)
    doc = gerar_html(rdm, "Requisição de Mudança — X")
    assert '"gerado": "2026-12-15T10:00:00"' in doc
    assert "<!--LOGO-->" not in doc and 'class="logo"' in doc
    assert "data:image/jpeg;base64," in doc
    assert "<title>Requisição de Mudança — X</title>" in doc


if __name__ == "__main__":
    testes = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in testes:
        t()
        print("ok", t.__name__)
    print("%d testes passaram" % len(testes))
