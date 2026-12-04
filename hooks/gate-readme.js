// Hook PreToolUse (Bash): avisa, sem bloquear, quando o README do projeto está defasado em relação aos
// documentos de arquitetura e de entrega. Quem decide "em dia" é readme_indice.py (único cálculo do hash).
// Só age em git commit de projeto que declara "Tipo:" no CLAUDE.md, como o gate-review.
// Escape: [skip-readme] na mensagem do commit. Nunca atrapalha o fluxo: qualquer falha libera em silêncio.
const path = require('path');
const { spawnSync } = require('child_process');
const { RE_COMMIT, pastaAlvo, raizDoProjeto, declaraTipo } = require('./gate-review.js');

const CODIGO_DE_DEFASAGEM = 1;
const ESCAPE = '[skip-readme]';
const INTERPRETADORES = ['python', 'python3', 'py'];
const VERIFICADOR = path.join(__dirname, '..', 'skills', 'sankhya-arquitetura', 'scripts', 'readme_indice.py');

// Motivos da defasagem (linhas), ou [] quando em dia ou quando o verificador não pôde rodar.
function motivosDeDefasagem(raiz) {
  for (const interpretador of INTERPRETADORES) {
    const r = spawnSync(interpretador, ['-X', 'utf8', VERIFICADOR, 'verificar', raiz], { encoding: 'utf8' });
    if (r.error) continue;
    return r.status === CODIGO_DE_DEFASAGEM ? r.stdout.split(/\r?\n/).filter(Boolean) : [];
  }
  return [];
}

function mensagemDeAviso(motivos) {
  return (
    `README do projeto desatualizado em relação à documentação:\n${motivos.map((m) => `  - ${m}`).join('\n')}\n` +
    `Atualize antes de commitar: rode a skill sankhya-arquitetura (passo 7) ou o comando ` +
    `"python <plugin>/skills/sankhya-arquitetura/scripts/readme_indice.py atualizar <raiz>" e inclua o README no commit. ` +
    `Para ignorar neste commit, ponha ${ESCAPE} na mensagem.`
  );
}

// { aviso } com o texto, ou {} quando não há nada a dizer.
function avaliar(entrada) {
  try {
    const comando = entrada && entrada.tool_input && entrada.tool_input.command;
    if (typeof comando !== 'string' || !RE_COMMIT.test(comando) || comando.includes(ESCAPE)) return {};
    const raiz = raizDoProjeto(pastaAlvo(comando, entrada.cwd || process.cwd()));
    if (!declaraTipo(raiz)) return {};
    const motivos = motivosDeDefasagem(raiz);
    return motivos.length ? { aviso: mensagemDeAviso(motivos) } : {};
  } catch {
    return {};
  }
}

function executarComoHook() {
  let texto = '';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data', (parte) => (texto += parte));
  process.stdin.on('end', () => {
    let entrada = null;
    try {
      entrada = JSON.parse(texto);
    } catch {
      process.exit(0);
    }
    const { aviso } = avaliar(entrada);
    if (aviso) {
      process.stdout.write(
        JSON.stringify({
          systemMessage: aviso,
          hookSpecificOutput: { hookEventName: 'PreToolUse', additionalContext: aviso },
        }) + '\n',
      );
    }
    process.exit(0);
  });
}

if (require.main === module) executarComoHook();

module.exports = { avaliar };
