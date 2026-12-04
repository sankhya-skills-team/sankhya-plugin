"""Abre o HTML gerado em um Chrome ou Edge sem janela e percorre a interface: todas as seções, o painel de um passo e o tour
inteiro. Pega o que o teste de texto não pega (função apagada, erro de JavaScript ao trocar de seção).

Uso: python smoke_navegador.py <arquivo.html>   (imprime o resultado em JSON; sai com 1 se houver erro)
Sem navegador instalado, não roda e sai com 0 avisando.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

NAVEGADORES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "google-chrome", "chromium", "chromium-browser", "microsoft-edge",
)
ORCAMENTO_VIRTUAL_MS = 30000
TEMPO_MAXIMO_S = 120
SCRIPT_DO_SMOKE = """
<script>
(async () => {
  const w = ms => new Promise(s => setTimeout(s, ms)), erros = [], r = {};
  window.addEventListener('error', e => erros.push(String(e.message)));
  try {
    const menu = [...document.querySelectorAll('nav button')];
    r.secoes = [];
    for (const b of menu) { b.click(); await w(60); r.secoes.push(document.querySelector('#tituloSecao').textContent); }
    menu[0].click(); await w(60);
    document.querySelector('.no').click(); await w(500);
    r.painelAbriu = document.querySelector('#painel').classList.contains('aberto');
    document.querySelector('#painel .fechar').click();
    document.querySelector('#tourBtn').click(); await w(200);
    let etapas = 0;
    r.titulosDoTour = [];
    while (!document.querySelector('#tour').hidden && etapas < 80) { etapas++; r.titulosDoTour.push(document.querySelector('#tourTitulo').textContent); document.querySelector('[data-a="proximo"]').click(); await w(260); }  // espera cobre as etapas puladas em cadeia
    r.etapasDoTour = etapas;
    r.nos = document.querySelectorAll('.no').length;
  } catch (e) { erros.push(String(e)); }
  r.erros = erros;
  const pre = document.createElement('pre'); pre.id = 'smoke'; pre.textContent = JSON.stringify(r); document.body.appendChild(pre);
})();
</script>
"""


def achar_navegador():
    for caminho in NAVEGADORES:
        if os.path.isfile(caminho) or shutil.which(caminho):
            return caminho
    return None


def executar(html):
    """Resultado do percurso (dict) ou None se não há navegador."""
    navegador = achar_navegador()
    if not navegador:
        return None
    with tempfile.TemporaryDirectory(prefix="smoke-") as pasta:
        copia = os.path.join(pasta, "smoke.html")
        with open(html, encoding="utf-8") as f:
            texto = f.read()
        with open(copia, "w", encoding="utf-8") as f:
            f.write(texto.replace("</body>", SCRIPT_DO_SMOKE + "</body>"))
        resultado = subprocess.run(
            [navegador, "--headless", "--disable-gpu", "--no-sandbox", "--virtual-time-budget=%d" % ORCAMENTO_VIRTUAL_MS,
             "--dump-dom", "file:///" + copia.replace("\\", "/")],
            capture_output=True, timeout=TEMPO_MAXIMO_S)
    dom = resultado.stdout.decode("utf-8", "replace")
    achado = re.search(r'<pre id="smoke">(.*?)</pre>', dom, re.S)
    if not achado:
        return {"erros": ["o percurso não terminou (sem resultado no DOM)"]}
    return json.loads(achado.group(1).replace("&quot;", '"').replace("&amp;", "&"))


def main(argv):
    if not argv:
        sys.exit("uso: python smoke_navegador.py <arquivo.html>")
    resultado = executar(argv[0])
    if resultado is None:
        print("sem navegador instalado: percurso não executado")
        return
    print(json.dumps(resultado, ensure_ascii=False))
    sys.exit(1 if resultado["erros"] else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
