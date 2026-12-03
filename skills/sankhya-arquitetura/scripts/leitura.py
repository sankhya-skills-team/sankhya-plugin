"""Leitura de arquivos e de SQL, comum aos extratores de Addon Studio e de Módulo Java.

Sem dependência dos outros módulos da skill, para os dois extratores poderem importá-lo sem ciclo.
"""

import os
import re

PASTAS_IGNORADAS = {"build", "buildGradle", ".gradle", "node_modules", ".git", "out", "target"}

RE_COMENTARIO_SQL = re.compile(r"--[^\n]*|/\*.*?\*/", re.S)
RE_TEXTO_SQL = re.compile(r"'(?:[^']|'')*'")
RE_PALAVRA_SQL = re.compile(r"[A-Za-z_][\w$]*")
RE_OPERACAO_SQL = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|MERGE|CALL|EXEC|EXECUTE|BEGIN)\b", re.I)
# tabela nativa em SQL: sem AD_, que ali quase sempre é coluna de campo adicional
RE_TABELA_NATIVA_EM_SQL = re.compile(r"^T(?:GF|SI|FP|CS|CB|GW|ZB|LO|CI|RM)[A-Z0-9]{3,}$")


def decodificar(dados):
    """UTF-8 quando válido, senão ISO-8859-1 (os fontes e XMLs do Sankhya são ISO)."""
    try:
        return dados.decode("utf-8")
    except UnicodeDecodeError:
        return dados.decode("latin-1")


def ler(caminho):
    with open(caminho, "rb") as f:
        return decodificar(f.read())


def arquivos(raiz, filtro):
    """Caminhos sob raiz, em ordem estável, pulando pastas de build."""
    achados = []
    for pasta, dirs, nomes in os.walk(raiz):
        dirs[:] = sorted(d for d in dirs if d not in PASTAS_IGNORADAS)
        for nome in sorted(nomes):
            caminho = os.path.join(pasta, nome)
            if filtro(caminho):
                achados.append(caminho)
    return achados


def relativo(raiz, caminho):
    return os.path.relpath(caminho, raiz).replace(os.sep, "/")


def primeira_frase(comentario):
    """Primeira frase de um Javadoc (conteúdo entre /** e */), sem tags nem marcações."""
    texto = re.sub(r"^\s*\*+ ?", "", comentario, flags=re.M)
    texto = re.split(r"(?m)^\s*@\w+", texto)[0]
    texto = re.sub(r"\{@\w+\s+([^}]*)\}", r"\1", texto)
    texto = " ".join(texto.split())
    return re.split(r"(?<=[.!?])\s", texto)[0].rstrip(".").strip()


def analisar_sql(texto):
    """(descrição do cabeçalho, operações, palavras em maiúsculas, texto sem comentário e sem literais)."""
    cabecalho = RE_COMENTARIO_SQL.match(texto.lstrip())
    descricao = primeira_frase(re.sub(r"^\s*(--|/\*+|\*/)", "", cabecalho.group(0), flags=re.M)) if cabecalho else ""
    limpo = RE_TEXTO_SQL.sub("''", RE_COMENTARIO_SQL.sub(" ", texto))
    operacoes = list(dict.fromkeys(o.upper() for o in RE_OPERACAO_SQL.findall(limpo)))
    palavras = sorted({p.upper() for p in RE_PALAVRA_SQL.findall(limpo)})
    return descricao, operacoes, palavras, limpo


RE_CRIACAO_DE_OBJETO = re.compile(
    r"\bCREATE\s+(?:OR\s+REPLACE\s+)?(?:UNIQUE\s+)?(PROCEDURE|FUNCTION|TRIGGER|VIEW|TABLE|INDEX|SEQUENCE|PACKAGE)"
    r"(?:\s+BODY)?\s+(?:IF\s+NOT\s+EXISTS\s+)?([\w$.\"]+)", re.I)


def criacoes_de_objeto(limpo):
    """[(tipo, nome em maiúsculas, posição do fim do comando)] dos CREATE de procedure, function, trigger, view..."""
    return [(m.group(1).upper(), m.group(2).strip('"').split(".")[-1].upper(), m.end())
            for m in RE_CRIACAO_DE_OBJETO.finditer(limpo)]


def eh_tabela_nativa_em_sql(palavra):
    return bool(RE_TABELA_NATIVA_EM_SQL.match(palavra))
