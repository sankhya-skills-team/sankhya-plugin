"""Fluxo por método: o corpo de cada método da classe e para quem ele chama.

Serve para rastrear o que um passo do processo usa de verdade (do método do serviço para dentro), em vez de
listar toda classe cujo nome aparece no código. Análise textual, sem resolver tipos: injeção por interface sem
implementação no projeto, reflexão e chamadas encadeadas (a.b().c()) não são seguidas.
"""

import re

PALAVRAS_DE_CONTROLE = {"if", "for", "while", "switch", "catch", "synchronized", "return", "new", "else", "try",
                        "do", "throw", "super", "this"}
CONSTRUTOR = "<init>"
RE_ASSINATURA = re.compile(
    r"^[ \t]*(?:@\w+(?:\([^)]*\))?\s+)*(?:(?:public|protected|private|static|final|synchronized|abstract|default)\s+)*"
    r"(?:<[^>]+>\s+)?(?:([\w.]+(?:<[^;{}()]*?>)?(?:\[\])*)\s+)?(\w+)\s*\(([^{};]*?)\)\s*(?:throws\s+[\w.,\s]+)?\{", re.M)
RE_DECLARACAO = re.compile(r"\b([A-Z]\w*)(?:<[^;(){}]*?>)?(?:\[\])*\s+(\w+)\s*(?=[=;,):])")
RE_CHAMADA_QUALIFICADA = re.compile(r"\b(\w+)\s*\.\s*(\w+)\s*\(")
RE_NOVO = re.compile(r"\bnew\s+(\w+)\b")
RE_REFERENCIA_DE_METODO = re.compile(r"\b(\w+)::(\w+)")
RE_CHAMADA_SIMPLES = re.compile(r"(?<![.\w])(\w+)\s*\(")
RE_HERANCA = re.compile(r"\b(?:class|interface)\s+\w+(?:\s*<[^>{]*>)?(?:\s+extends\s+([\w.,<>\s]+?))?(?:\s+implements\s+([\w.,<>\s]+?))?\s*\{")


def mascarar(fonte):
    """Mesmo texto com comentários e o conteúdo de textos literais trocados por espaços (posições preservadas)."""
    saida, i, n = list(fonte), 0, len(fonte)
    while i < n:
        c, proximo = fonte[i], fonte[i + 1] if i + 1 < n else ""
        if c == "/" and proximo == "/":
            while i < n and fonte[i] != "\n":
                saida[i] = " "
                i += 1
        elif c == "/" and proximo == "*":
            fim = fonte.find("*/", i + 2)
            fim = n if fim < 0 else fim + 2
            for k in range(i, fim):
                saida[k] = " " if fonte[k] != "\n" else "\n"
            i = fim
        elif c in "\"'":
            j = i + 1
            while j < n and fonte[j] != c and fonte[j] != "\n":
                j += 2 if fonte[j] == "\\" else 1
            for k in range(i + 1, min(j, n)):
                saida[k] = " "
            i = j + 1
        else:
            i += 1
    return "".join(saida)


def _fim_do_bloco(mascara, abre_chave):
    nivel = 0
    for i in range(abre_chave, len(mascara)):
        if mascara[i] == "{":
            nivel += 1
        elif mascara[i] == "}":
            nivel -= 1
            if nivel == 0:
                return i
    return len(mascara)


def corpos_dos_metodos(fonte, mascara, nome_da_classe):
    """{nome: (texto original, texto mascarado)}; sobrecargas são somadas. Construtor aparece como '<init>'."""
    corpos = {}
    for m in RE_ASSINATURA.finditer(mascara):
        tipo, nome = m.group(1), m.group(2)
        if nome in PALAVRAS_DE_CONTROLE or tipo in PALAVRAS_DE_CONTROLE:
            continue
        if tipo is None and nome != nome_da_classe:
            continue                                  # sem tipo de retorno só vale para construtor
        inicio = m.end()
        fim = _fim_do_bloco(mascara, inicio - 1)
        chave = CONSTRUTOR if tipo is None else nome
        original, mascarado = corpos.get(chave, ("", ""))
        corpos[chave] = (original + "\n" + fonte[inicio:fim], mascarado + "\n" + mascara[inicio:fim])
    return corpos


def tipos_declarados(mascara, conhecidos):
    """{variável: Tipo} para declarações (campo, parâmetro, local) cujo tipo é uma classe do projeto."""
    return {nome: tipo for tipo, nome in RE_DECLARACAO.findall(mascara) if tipo in conhecidos}


def chamadas(corpo_mascarado, nome_da_classe, variaveis, metodos_proprios, conhecidos):
    """Pares (classe simples, método) que o corpo chama, entre as classes do projeto."""
    alvos = set()
    for quem, metodo in RE_CHAMADA_QUALIFICADA.findall(corpo_mascarado) + RE_REFERENCIA_DE_METODO.findall(corpo_mascarado):
        if quem == "this":
            alvos.add((nome_da_classe, metodo))
        elif quem in variaveis:
            alvos.add((variaveis[quem], metodo))
        elif quem in conhecidos:
            alvos.add((quem, metodo))
    for tipo in RE_NOVO.findall(corpo_mascarado):
        if tipo in conhecidos:
            alvos.add((tipo, CONSTRUTOR))
    for nome in RE_CHAMADA_SIMPLES.findall(corpo_mascarado):
        if nome in metodos_proprios and nome not in PALAVRAS_DE_CONTROLE:
            alvos.add((nome_da_classe, nome))
    return alvos


def supertipos(mascara):
    """Nomes simples do que a classe estende ou implementa."""
    nomes = []
    for m in RE_HERANCA.finditer(mascara):
        for grupo in m.groups():
            nomes += [re.sub(r"<.*", "", t).split(".")[-1].strip() for t in re.split(r",(?![^<]*>)", grupo or "") if t.strip()]
    return nomes
