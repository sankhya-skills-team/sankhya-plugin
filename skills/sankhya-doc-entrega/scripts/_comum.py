"""Utilitarios compartilhados entre gerar_html.py e gerar_docx.py.

Cuida de: leitura e validacao do JSON de entrada, versionamento/backup do
documento anterior, historico de versoes e rascunho (documento em construcao
por fase, sem versao). Sem dependencias externas.
"""

import json
import os
import re
import subprocess
import sys
from datetime import date

import _brand as B

HISTORICO = ".historico-entregas.json"

# O rascunho e o documento montado fase a fase: so ganha versao quando e
# entregue ao cliente. Ate la o arquivo e reescrito, sem backup nem historico.
VERSAO_RASCUNHO = "rascunho"
ROTULO_RASCUNHO = "Rascunho"

# Tipos aceitos nos itens do checklist de deploy. Tipo fora da lista nao e
# aceito: use "outro" com o campo "rotulo".
TIPOS_CHECKLIST = frozenset(B.LABEL_CHECKLIST)

# Papeis das assinaturas quando o dados.json nao informa nenhuma: os cinco do
# modelo DS v.4, na ordem da grade (duas colunas). Ficam aqui, e nao em cada
# gerador, porque os dois formatos tem de assinar igual.
ASSINATURAS_PADRAO = [{"nome": "", "funcao": f} for f in (
    "Líder do Projeto", "Gerente de Projetos — Sankhya", "Desenvolvedor",
    "Solicitante", "Consultor")]


# ── Entrada ────────────────────────────────────────────────────────

def carregar_dados(argv):
    """Le o JSON de entrada informado na linha de comando e o valida."""
    if len(argv) < 2:
        sys.exit("uso: python %s <dados.json>" % os.path.basename(argv[0]))
    with open(argv[1], encoding="utf-8") as f:
        dados = json.load(f)
    problemas = validar_dados(dados)
    if problemas:
        sys.exit("dados.json inválido:\n- " + "\n- ".join(problemas))
    return dados


def validar_dados(dados):
    """Lista de problemas do dados.json (vazia quando esta valido).

    Hoje valida o checklist de deploy: tipo desconhecido saia no documento com
    o texto digitado, sem rotulo nem aviso. Agora o tipo precisa estar na lista
    ou ser "outro" com "rotulo".
    """
    problemas = []
    checklist = dados.get("checklist_deploy") or {}
    for grupo in ("pre_requisitos", "pos_deploy"):
        for i, item in enumerate(checklist.get(grupo) or []):
            onde = "checklist_deploy.%s[%d]" % (grupo, i)
            tipo = item.get("tipo", "")
            if tipo not in TIPOS_CHECKLIST:
                problemas.append("%s: tipo %r não existe (use um de: %s)"
                                 % (onde, tipo, ", ".join(sorted(TIPOS_CHECKLIST))))
            elif tipo == "outro" and not item.get("rotulo"):
                problemas.append('%s: tipo "outro" exige o campo "rotulo"' % onde)
    return problemas


def rotulo_tipo_checklist(item):
    """Rotulo do tipo do item: "outro" usa o rotulo declarado no proprio item."""
    tipo = item.get("tipo", "")
    if tipo == "outro":
        return item.get("rotulo") or B.LABEL_CHECKLIST["outro"]
    return B.LABEL_CHECKLIST.get(tipo, tipo)


def item_marcado(checklist, item):
    """True se o item do checklist foi marcado no documento anterior."""
    return nome_item_checklist(item) in (checklist.get("marcados") or [])


def rotulo_versao(versao):
    """Versao como aparece no documento: o rascunho nao tem numero."""
    return ROTULO_RASCUNHO if versao == VERSAO_RASCUNHO else versao


def exigir_arquivo_fechado(caminho):
    """Encerra com mensagem clara se o arquivo esta aberto em outro programa.

    No Windows o Word bloqueia a escrita enquanto o .docx esta aberto; sem esta
    checagem o erro sairia como um PermissionError sem explicacao.
    """
    if not os.path.exists(caminho):
        return
    try:
        with open(caminho, "ab"):
            pass
    except PermissionError:
        sys.exit("O arquivo está aberto em outro programa (por exemplo, o Word): %s\n"
                 "Feche o arquivo e rode de novo." % caminho)


# Travessao e marca de texto gerado por IA: o lint da Etapa 6.5 barra na prosa.
_TRAVESSAO = re.compile(r"\s*[—–]\s*|\s+--\s+")


def normalizar_travessao(texto):
    """Troca travessao por virgula, para texto importado de Markdown passar no lint."""
    return _TRAVESSAO.sub(", ", str(texto)).strip()


def garantir(modulo, pacote=None):
    """Importa um modulo, instalando o pacote via pip se necessario.

    Usa sys.executable -m pip para funcionar em Windows, Linux e venv.
    """
    try:
        return __import__(modulo)
    except ImportError:
        pass
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet",
                           pacote or modulo])
    return __import__(modulo)


# ── Evidencias ─────────────────────────────────────────────────────

def coletar_evidencias(dados):
    """Resolve as evidencias de cada teste em caminhos absolutos.

    Retorna (coletadas, faltando), onde coletadas e
    [(func, teste, [(caminho, legenda), ...]), ...] na ordem em que aparecem no
    documento. Arquivo declarado e ausente nao interrompe a geracao: entra em
    `faltando` e o gerador avisa no stderr e no JSON de saida. Falha de coleta e
    problema de captura, nao motivo para ficar sem documento.
    """
    pasta_padrao = os.path.join(
        os.path.dirname(os.path.abspath(dados["arquivo_saida"])), "evidencias")
    base = dados.get("pasta_evidencias") or pasta_padrao

    coletadas, faltando = [], []
    for fi, func in enumerate(dados.get("funcionalidades", []), 1):
        for ti, teste in enumerate(func.get("testes") or [], 1):
            itens = []
            for ev in teste.get("evidencias") or []:
                arquivo = ev.get("arquivo", "")
                if not arquivo:
                    continue
                caminho = arquivo if os.path.isabs(arquivo) else os.path.join(base, arquivo)
                if not os.path.exists(caminho):
                    faltando.append({"caso": "hom-fc%d-%d" % (fi, ti),
                                     "teste": teste.get("nome", ""),
                                     "arquivo": caminho})
                    continue
                itens.append((caminho, ev.get("legenda", "")))
            if itens:
                coletadas.append((func, teste, itens))

    # O console do Windows fica em cp1252: nome de teste com caractere fora da
    # pagina de codigo derrubaria o aviso -- e com ele a geracao inteira.
    if faltando and hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(errors="replace")
    for f in faltando:
        sys.stderr.write("AVISO evidencia nao encontrada: %s (%s) -> %s\n"
                         % (f["caso"], f["teste"], f["arquivo"]))
    return coletadas, faltando


# ── Versionamento ──────────────────────────────────────────────────

def _caminho_historico(pasta):
    return os.path.join(pasta, HISTORICO)


def _ler_historico(pasta):
    caminho = _caminho_historico(pasta)
    if not os.path.exists(caminho):
        return {}
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (ValueError, OSError):
        # historico corrompido nao pode impedir a geracao do documento
        return {}


def _gravar_historico(pasta, historico):
    with open(_caminho_historico(pasta), "w", encoding="utf-8") as f:
        json.dump(historico, f, ensure_ascii=False, indent=2)


def resolver_versao(arquivo_saida, changelog, autor="", rascunho=False):
    """Determina a versao, faz backup do documento anterior e registra o historico.

    Retorna (versao, backup_ou_None, lista_historico) onde lista_historico ja
    inclui a entrada da versao atual, mais recente primeiro. Entradas gravadas
    antes da coluna AUTOR nao tem a chave "autor".

    Rascunho: documento ainda nao entregue ao cliente. Nao tem numero, backup nem
    historico: o arquivo e so reescrito. A primeira geracao sem rascunho depois
    dele e a 1.0. Depois da primeira entrega o rascunho deixa de existir: cada
    geracao e uma versao nova.
    """
    pasta = os.path.dirname(arquivo_saida)
    os.makedirs(pasta, exist_ok=True)
    base, ext = os.path.splitext(os.path.basename(arquivo_saida))
    historico = _ler_historico(pasta)
    chave = base + ext            # a chave separa .html de .docx do mesmo modulo
    entradas = historico.get(chave, [])

    if rascunho:
        if entradas:
            sys.exit("Este documento já tem a versão %s entregue; um rascunho a "
                     "sobrescreveria. Gere sem rascunho para criar a próxima versão."
                     % entradas[0]["versao"])
        return VERSAO_RASCUNHO, None, [{
            "versao": VERSAO_RASCUNHO, "data": date.today().strftime("%d/%m/%Y"),
            "autor": autor,
            "alteracoes": ["Rascunho em construção: ainda não entregue ao cliente."]}]

    backup = None
    anterior = None
    if os.path.exists(arquivo_saida):
        anterior = entradas[0]["versao"] if entradas else _versao_no_arquivo(arquivo_saida)
    if anterior and anterior != VERSAO_RASCUNHO:
        major, minor = (int(p) for p in anterior.split("."))
        versao = "%d.%d" % (major, minor + 1)
        backup = os.path.join(pasta, "%s v%s%s" % (base, anterior, ext))
        if os.path.exists(backup):
            os.remove(backup)
        os.rename(arquivo_saida, backup)
    else:
        # sem arquivo, ou com um rascunho (nunca entregue): primeira versao
        versao = "1.0"

    entradas.insert(0, {
        "versao": versao,
        "data": date.today().strftime("%d/%m/%Y"),
        "autor": autor,
        "alteracoes": list(changelog) if changelog else
                      (["Primeira versão do documento."] if versao == "1.0" else []),
    })
    historico[chave] = entradas
    _gravar_historico(pasta, historico)
    return versao, backup, entradas


def _versao_no_arquivo(caminho):
    """Fallback quando o sidecar de historico nao existe (docs gerados antes)."""
    if caminho.lower().endswith(".docx"):
        try:
            from docx import Document
            v = Document(caminho).core_properties.version
            if v and re.match(r"^(\d+\.\d+|%s)$" % VERSAO_RASCUNHO, v):
                return v
        except Exception:
            pass
        return "1.0"
    try:
        with open(caminho, encoding="utf-8") as f:
            cabecalho = f.read(4000)
    except OSError:
        return "1.0"
    m = re.search(r'name="doc-versao"\s+content="(\d+\.\d+|%s)"' % VERSAO_RASCUNHO, cabecalho)
    return m.group(1) if m else "1.0"


# ── Formatacao ─────────────────────────────────────────────────────

def parse_personas(itens):
    """Aceita ['Nome — Funcao', ...] ou [{'nome':..,'funcao':..}, ...]."""
    pessoas = []
    for item in itens or []:
        if isinstance(item, dict):
            pessoas.append({"nome": item.get("nome", ""),
                            "funcao": item.get("funcao", "")})
            continue
        linha = str(item).strip()
        if not linha:
            continue
        for sep in ("—", "–", " - "):
            if sep in linha:
                nome, funcao = linha.split(sep, 1)
                pessoas.append({"nome": nome.strip(), "funcao": funcao.strip()})
                break
        else:
            pessoas.append({"nome": linha, "funcao": ""})
    return pessoas


def autor_atual(responsavel):
    """Quem assina a versao atual: 'Dev A -> Dev B (a partir da v1.1)' vira 'Dev B'."""
    ultimo = str(responsavel or "").split("→")[-1]
    return re.sub(r"\s*\(.*\)\s*$", "", ultimo).strip()


# Campos do item de checklist exibidos como detalhe: (chave, rotulo, monoespacado).
# Rotulo None = texto livre, sem prefixo.
CAMPOS_DETALHE = [
    ("arquivo", "Arquivo", True), ("entidade", "Entidade", True),
    ("tipo_sankhya", "Tipo", False), ("classe", "Classe", True),
    ("perfis", "Perfis", False), ("onde", "Onde fazer", False),
    ("descricao", None, False),
    ("tipo_valor", "Tipo", False), ("valor_padrao", "Padrão", True),
    ("caminho_servidor", "Destino", True), ("observacao", None, False),
]


def nome_item_checklist(item):
    return item.get("nome_exibicao") or item.get("nome") or item.get("arquivo", "")


def detalhes_checklist(item):
    """[(rotulo, valor, mono)] do item, sem repetir o que ja virou o nome."""
    nome = nome_item_checklist(item)
    return [(rotulo, str(item[chave]), mono) for chave, rotulo, mono in CAMPOS_DETALHE
            if item.get(chave) and item.get(chave) != nome]
