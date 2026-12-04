"""Índice de documentação no README do projeto: verifica se está em dia e atualiza o bloco.

Uso:
  python readme_indice.py verificar <raiz>              exit 0 = em dia (ou nada a indexar); exit 1 = defasado, motivos no stdout
  python readme_indice.py atualizar <raiz> [--criar]    grava o bloco do índice; --criar monta um README mínimo se não houver

Os documentos vêm do disco: arquitetura (`arquitetura-*.html` em pasta `arquitetura/`) e entrega (`Entrega - *.html|docx`
em `Documentacao/`, ou `.html|docx` em `docs/entrega/`). O estado deles vira um hash gravado no próprio README
(`cobre=`), então hook e skills decidem "em dia" comparando hash, sem mtime e sem reler o diff. Único lugar que
calcula esse hash: não reimplementar em hook nem em skill.
"""

import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from leitura import arquivos, relativo

INICIO = "<!-- sankhya-readme:inicio"
FIM = "<!-- sankhya-readme:fim -->"
RE_BLOCO = re.compile(re.escape(INICIO) + r"(?: cobre=(\w+))? -->.*?" + re.escape(FIM), re.S)
INICIO_DA_ARQUITETURA = "<!-- sankhya-arquitetura:inicio -->"
NOMES_DO_README = ("README.md", "readme.md", "Readme.md")
TAMANHO_DO_HASH = 16
PASTA_IGNORADA_EXTRA = ".claude"
EXTENSOES_DA_ENTREGA = (".html", ".docx")
SKILL_ARQUITETURA = "sankhya-arquitetura"
SKILL_ENTREGA = "sankhya-doc-entrega"
ESQUELETO = """# {nome}

> Tipo do projeto: pendente (Addon Studio ou Módulo Java) · Versão alvo do Sankhya: pendente

## Resumo

Pendente: uma linha do que o projeto entrega.

## Instalação

Pendente: ordem de instalação (scripts de banco, `metadados.zip`, JAR ou addon).

## Parâmetros do sistema

Pendente: parâmetros exigidos, se houver.

## Convenção de commit

Conventional Commits, no padrão da skill `sankhya-commit`.
"""


def _tipo_do_documento(rel):
    """'arquitetura', 'entrega' ou None, pelo caminho relativo (com `/`)."""
    pasta, _, nome = rel.rpartition("/")
    pastas = [p.lower() for p in pasta.split("/")]
    if nome.startswith("arquitetura-") and nome.endswith(".html") and pastas[-1:] == ["arquitetura"]:
        return "arquitetura"
    if not nome.lower().endswith(EXTENSOES_DA_ENTREGA):
        return None
    if nome.startswith("Entrega - ") and pastas[-1:] == ["documentacao"]:
        return "entrega"
    if pastas[:2] == ["docs", "entrega"]:
        return "entrega"
    return None


def descobrir(raiz):
    """[(tipo, caminho relativo, caminho absoluto)] dos documentos do projeto, em ordem estável."""
    achados = []
    for caminho in arquivos(raiz, lambda c: True):
        rel = relativo(raiz, caminho)
        if rel.split("/")[0] == PASTA_IGNORADA_EXTRA:
            continue
        tipo = _tipo_do_documento(rel)
        if tipo:
            achados.append((tipo, rel, caminho))
    return sorted(achados, key=lambda d: (d[0], d[1]))


def calcular_hash(documentos):
    """Hash do estado dos documentos: tipo, caminho e conteúdo de cada um."""
    resumo = hashlib.sha256()
    for tipo, rel, caminho in documentos:
        with open(caminho, "rb") as f:
            conteudo = hashlib.sha256(f.read()).hexdigest()
        resumo.update(("%s|%s|%s\n" % (tipo, rel, conteudo)).encode("utf-8"))
    return resumo.hexdigest()[:TAMANHO_DO_HASH]


def _caminho_do_readme(raiz):
    for nome in NOMES_DO_README:
        caminho = os.path.join(raiz, nome)
        if os.path.isfile(caminho):
            return caminho
    return None


def _ler(caminho):
    with open(caminho, encoding="utf-8", newline="") as f:
        return f.read()


def motivos_de_defasagem(raiz):
    """Lista do que está fora de dia; vazia se em dia ou se não há documento a indexar."""
    documentos = descobrir(raiz)
    if not documentos:
        return []
    caminho = _caminho_do_readme(raiz)
    if caminho is None:
        return ["README.md não existe e há %d documento(s) a indexar" % len(documentos)]
    readme = _ler(caminho)
    motivos = ["%s `%s` não aparece no README" % (tipo, rel)
               for tipo, rel, _ in documentos if os.path.basename(rel) not in readme]
    bloco = RE_BLOCO.search(readme)
    if bloco is None:
        motivos.append("bloco do índice (sankhya-readme) ausente")
    elif bloco.group(1) != calcular_hash(documentos):
        motivos.append("documento regerado ou alterado desde o último registro no índice")
    return motivos


def _linhas_da_tabela(documentos, readme):
    linhas = []
    tem_arquitetura = any(t == "arquitetura" for t, _, _ in documentos)
    if tem_arquitetura and INICIO_DA_ARQUITETURA in readme:
        linhas.append("| Arquitetura | ver a seção «Documentação de arquitetura» |")
    elif tem_arquitetura:
        linhas += ["| Arquitetura | `%s` |" % rel for t, rel, _ in documentos if t == "arquitetura"]
    else:
        linhas.append("| Arquitetura | pendente: rodar a skill `%s` |" % SKILL_ARQUITETURA)
    entregas = [rel for t, rel, _ in documentos if t == "entrega"]
    linhas += ["| Entrega | `%s` |" % rel for rel in entregas] or [
        "| Entrega | pendente: rodar a skill `%s` |" % SKILL_ENTREGA]
    return linhas


def montar_bloco(documentos, readme):
    cabecalho = "%s cobre=%s -->" % (INICIO, calcular_hash(documentos))
    return "\n".join([cabecalho, "## Documentação", "", "| Documento | Onde |", "|---|---|",
                      *_linhas_da_tabela(documentos, readme), FIM])


def aplicar_bloco(readme, documentos):
    """README com o bloco criado ou substituído; o resto do texto fica como está."""
    bloco = montar_bloco(documentos, readme)
    if RE_BLOCO.search(readme):
        return RE_BLOCO.sub(lambda _: bloco, readme)
    return readme.rstrip("\n") + "\n\n" + bloco + "\n"


def atualizar(raiz, criar=False):
    """Grava o bloco no README e devolve o caminho; None se não há README e `criar` é falso."""
    caminho = _caminho_do_readme(raiz)
    if caminho is None and not criar:
        return None
    caminho = caminho or os.path.join(raiz, "README.md")
    base = _ler(caminho) if os.path.isfile(caminho) else ESQUELETO.format(nome=os.path.basename(os.path.abspath(raiz)))
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        f.write(aplicar_bloco(base, descobrir(raiz)))
    return caminho


def main(argv):
    if len(argv) < 2 or argv[0] not in ("verificar", "atualizar"):
        sys.exit("uso: python readme_indice.py verificar|atualizar <raiz> [--criar]")
    comando, raiz = argv[0], argv[1]
    if comando == "verificar":
        motivos = motivos_de_defasagem(raiz)
        print("\n".join(motivos))
        sys.exit(1 if motivos else 0)
    caminho = atualizar(raiz, criar="--criar" in argv[2:])
    if caminho is None:
        sys.exit("README não encontrado em %s (use --criar para montar um mínimo)" % raiz)
    print(caminho)


if __name__ == "__main__":
    main(sys.argv[1:])
