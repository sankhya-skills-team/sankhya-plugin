"""Registra no README do projeto o documento de arquitetura gerado: uma linha por rotina, num bloco delimitado.

Uso: python registrar_readme.py <README.md> <processo.json> <arquivo.html> [caminho-a-exibir]

Só grava no README quando chamado; a skill pede o OK do usuário antes. Rodar de novo atualiza a linha da mesma
rotina (identificada pelo arquivo) e não duplica o bloco. O README precisa existir.
"""

import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import readme_indice

INICIO = "<!-- sankhya-arquitetura:inicio -->"
FIM = "<!-- sankhya-arquitetura:fim -->"
CABECALHO = ["| Rotina | Arquivo | Gerado em | Revisão |", "|---|---|---|---|"]
TEXTO_DO_BLOCO = ("## Documentação de arquitetura\n\n"
                  "Mapa explorável de cada rotina do addon, em HTML único e offline (abrir no navegador). Gerado pela skill "
                  "`sankhya-arquitetura` a partir do código e de um processo de negócio revisado por pessoa. Depois de "
                  "mudanças relevantes na rotina, gerar de novo.")
RE_BLOCO = re.compile(re.escape(INICIO) + r".*?" + re.escape(FIM), re.S)


def _celula(texto):
    return str(texto).replace("|", "/").replace("\n", " ").strip()


def _linhas_existentes(readme):
    """{arquivo: linha} das linhas da tabela do bloco atual."""
    bloco = RE_BLOCO.search(readme)
    linhas = {}
    for linha in (bloco.group(0).splitlines() if bloco else []):
        partes = [p.strip() for p in linha.strip().strip("|").split("|")]
        arquivo = partes[1].strip("`") if len(partes) == 4 else ""
        if linha.startswith("|") and arquivo not in ("", "Arquivo", "---"):
            linhas[arquivo] = linha
    return linhas


def registrar(readme, processo, arquivo_exibido, hoje=None):
    """Devolve o README com o bloco criado ou atualizado."""
    linhas = _linhas_existentes(readme)
    arquivo = _celula(arquivo_exibido.replace("\\", "/"))
    linhas[arquivo] = "| %s | `%s` | %s | %s |" % (
        _celula(processo["titulo"]), arquivo, (hoje or date.today()).strftime("%d/%m/%Y"),
        _celula(processo.get("revisadoPor") or "rascunho, ainda sem revisão"))
    bloco = "\n".join([INICIO, TEXTO_DO_BLOCO, ""] + CABECALHO + sorted(linhas.values()) + [FIM])
    if RE_BLOCO.search(readme):
        return RE_BLOCO.sub(lambda _: bloco, readme)
    return readme.rstrip("\n") + "\n\n" + bloco + "\n"


def main(argv):
    if len(argv) < 3:
        sys.exit("uso: python registrar_readme.py <README.md> <processo.json> <arquivo.html> [caminho-a-exibir]")
    caminho_readme, caminho_processo, caminho_html = argv[:3]
    if not os.path.isfile(caminho_readme):
        sys.exit("README não encontrado: %s (a skill não cria README)" % caminho_readme)
    with open(caminho_processo, encoding="utf-8") as f:
        processo = json.load(f)
    with open(caminho_readme, encoding="utf-8", newline="") as f:
        readme = f.read()
    exibido = argv[3] if len(argv) > 3 else os.path.basename(caminho_html)
    with open(caminho_readme, "w", encoding="utf-8", newline="") as f:
        f.write(registrar(readme, processo, exibido))
    readme_indice.atualizar(os.path.dirname(os.path.abspath(caminho_readme)))    # índice e hash no mesmo passo
    print(caminho_readme)


if __name__ == "__main__":
    main(sys.argv[1:])
