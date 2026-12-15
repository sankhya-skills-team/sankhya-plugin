"""Confere a coerência dos horários de uma RDM (o JSON salvo pela página ou gerado pelo montar_rdm.py).

Uso: python validar_rdm.py <rdm.json>
Imprime um JSON {"erros": [...], "avisos": [...]} e sai com 1 se houver erro.

Erro  = número que não bate (sequência, totais, indisponibilidade, janela de validação).
Aviso = algo que pede decisão de quem conhece o ambiente (ordem diferente entre os planos,
        passo sem reversão no retorno).
"""

import json
import re
import sys
import unicodedata

MIN_POR_HORA = 60


def minutos(hhmm):
    h, m = hhmm.strip().split(":")
    return int(h) * MIN_POR_HORA + int(m)


def hhmm(total):
    return "%02d:%02d" % divmod(total, MIN_POR_HORA)


def _sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c)).lower()


def tipo_passo(tarefa):
    """Classifica a tarefa para comparar o mesmo passo nos dois planos. None = passo próprio."""
    t = _sem_acento(tarefa)
    if t.startswith("parar"):
        return "parar"
    if t.startswith("iniciar"):
        return "iniciar"
    if re.search(r"\b(re)?(publicar|importar|instalar)\b.*\b(add-?on|modulo|jar|pacote)\b", t):
        return "publicar"
    return None


def _horario_ok(linha):
    return all(re.fullmatch(r"\d{2}:\d{2}", (v or "").strip()) for v in linha[1:3])


def _sequencia(nome, linhas, erros):
    """Confere formato e encadeamento; devolve (início, fim) do plano ou None."""
    if not linhas:
        return None
    for i, l in enumerate(linhas, 1):
        if not _horario_ok(l):
            erros.append("%s, linha %d: horário fora do formato HH:MM (%s - %s)." % (nome, i, l[1], l[2]))
            return None
        if minutos(l[2]) <= minutos(l[1]):
            erros.append("%s, linha %d (%s): término %s não é depois do início %s." % (nome, i, l[3], l[2], l[1]))
    for i in range(1, len(linhas)):
        ant, atu = linhas[i - 1], linhas[i]
        if ant[2] != atu[1]:
            tipo = "buraco" if minutos(atu[1]) > minutos(ant[2]) else "sobreposição"
            erros.append("%s: %s entre \"%s\" (termina %s) e \"%s\" (começa %s)."
                         % (nome, tipo, ant[3], ant[2], atu[3], atu[1]))
    return minutos(linhas[0][1]), minutos(linhas[-1][2])


def _confere_campo(campos, chave, rotulo, esperado, erros):
    atual = (campos.get(chave) or "").strip()
    if atual != esperado:
        erros.append("%s está %s; pelas tabelas deveria ser %s." % (rotulo, atual or "vazio", esperado))


def _duracoes_por_tipo(linhas):
    return {tipo_passo(l[3]): minutos(l[2]) - minutos(l[1]) for l in linhas if tipo_passo(l[3])}


def _ordem(linhas):
    return [t for t in (tipo_passo(l[3]) for l in linhas) if t in ("iniciar", "publicar")]


def validar(rdm):
    campos, tab = rdm.get("campos", {}), rdm.get("tabelas", {})
    trabalho, retorno = tab.get("trabalho") or [], tab.get("retorno") or []
    erros, avisos = [], []

    if not trabalho:
        return {"erros": ["Plano de trabalho vazio."], "avisos": []}
    jt = _sequencia("Plano de trabalho", trabalho, erros)
    jr = _sequencia("Plano de retorno", retorno, erros)
    if not jt or (retorno and not jr):
        return {"erros": erros, "avisos": avisos}
    ini, fim_trab = jt

    datas = {l[0] for l in trabalho + retorno}
    if campos.get("dataProp") and datas != {campos["dataProp"].strip()}:
        erros.append("Data proposta %s difere das datas dos planos (%s)."
                     % (campos["dataProp"], ", ".join(sorted(datas))))
    _confere_campo(campos, "inicio", "Início", hhmm(ini), erros)
    _confere_campo(campos, "durSem", "Duração sem fallback", hhmm(fim_trab - ini), erros)
    if jr:
        if jr[0] != fim_trab:
            erros.append("Plano de retorno começa %s, mas o trabalho termina %s." % (hhmm(jr[0]), hhmm(fim_trab)))
        _confere_campo(campos, "durCom", "Duração com fallback", hhmm(jr[1] - ini), erros)

    parada = next((l for l in trabalho if tipo_passo(l[3]) == "parar"), None)
    indisp = hhmm(fim_trab - minutos(parada[1])) if parada else "00:00"
    _confere_campo(campos, "indisp", "Indisponibilidade (da parada até a liberação)", indisp, erros)

    for i, l in enumerate(tab.get("validacao") or [], 1):
        if _horario_ok(l) and (minutos(l[1]) < ini or minutos(l[2]) > fim_trab):
            erros.append("Validação da mudança, linha %d (%s - %s) sai do plano de trabalho (%s - %s)."
                         % (i, l[1], l[2], hhmm(ini), hhmm(fim_trab)))

    dt, dr = _duracoes_por_tipo(trabalho), _duracoes_por_tipo(retorno)
    for passo in sorted(dt.keys() & dr.keys()):
        if dt[passo] != dr[passo]:
            erros.append("\"%s\" dura %d min no trabalho e %d min no retorno."
                         % (passo.capitalize(), dt[passo], dr[passo]))

    ot, orr = _ordem(trabalho), _ordem(retorno)
    if len(ot) == 2 and len(orr) == 2 and ot != orr:
        avisos.append("Ordem diferente entre os planos: trabalho faz %s, retorno faz %s. "
                      "Se publicar exige a aplicação no ar, o retorno deve seguir a mesma ordem."
                      % (" → ".join(ot), " → ".join(orr)))

    # passo próprio do trabalho tem reversão quando o retorno traz "Reverter: <mesma tarefa>" (como o montar_rdm.py escreve)
    padrao = re.compile(r"^(gerar backup|conferir|validar)")
    textos_retorno = [_sem_acento(l[3]) for l in retorno]
    for l in trabalho:
        tarefa = _sem_acento(l[3])
        if tipo_passo(l[3]) or padrao.match(tarefa) or "script" in tarefa:
            continue
        if not any(tarefa in r for r in textos_retorno):
            avisos.append("\"%s\" não tem reversão no plano de retorno. Confirme se precisa." % l[3])
    return {"erros": erros, "avisos": avisos}


def main():
    if len(sys.argv) != 2:
        sys.exit("uso: python validar_rdm.py <rdm.json>")
    with open(sys.argv[1], encoding="utf-8") as f:
        resultado = validar(json.load(f))
    sys.stdout.reconfigure(encoding="utf-8")  # console do Windows em cp1252 não imprime acentos nem "→"
    print(json.dumps(resultado, ensure_ascii=False, indent=1))
    sys.exit(1 if resultado["erros"] else 0)


if __name__ == "__main__":
    main()
