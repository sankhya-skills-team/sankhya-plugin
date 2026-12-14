// Testes do gate de review. Rodar: node --test ~/.claude/hooks/gate-review.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync, spawnSync } = require('node:child_process');
const { avaliar } = require('./gate-review.js');

const CODIGO_LIBERA = 0;
const CODIGO_BLOQUEIO = 2;
const UM_MINUTO_MS = 60 * 1000;

function git(cwd, ...args) {
  return execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', ...args], {
    cwd,
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'pipe'],
  });
}

function criarProjeto({ declaraTipo = true, tipo = 'Módulo Java', versao = null } = {}) {
  const raiz = fs.mkdtempSync(path.join(os.tmpdir(), 'gate-review-'));
  git(raiz, 'init', '-q');
  fs.writeFileSync(path.join(raiz, 'CLAUDE.md'), declaraTipo ? `# Projeto\n\nTipo: ${tipo}\n` : '# Projeto\n');
  if (versao) fs.writeFileSync(path.join(raiz, 'build.gradle'), `group = 'x'\nversion="${versao}"\n`);
  git(raiz, 'add', '-A');
  git(raiz, 'commit', '-q', '-m', 'inicial');
  return raiz;
}

function gravarJava(raiz, nome = 'Exemplo.java') {
  const arquivo = path.join(raiz, 'Java', 'src', nome);
  fs.mkdirSync(path.dirname(arquivo), { recursive: true });
  fs.writeFileSync(arquivo, 'class Exemplo {}\n');
  return arquivo;
}

function gravarRelatorio(raiz, mtimeMs) {
  const pasta = path.join(raiz, 'docs', 'reviews');
  fs.mkdirSync(pasta, { recursive: true });
  const arquivo = path.join(pasta, '2026-10-22_10-00.md');
  fs.writeFileSync(arquivo, '# review\n');
  fs.utimesSync(arquivo, new Date(mtimeMs), new Date(mtimeMs));
}

function definirMtime(arquivo, mtimeMs) {
  fs.utimesSync(arquivo, new Date(mtimeMs), new Date(mtimeMs));
}

const entrada = (comando, cwd) => ({ tool_name: 'Bash', tool_input: { command: comando }, cwd });

test('comando que não é commit nem tag é liberado', () => {
  const raiz = criarProjeto();
  gravarJava(raiz);
  assert.equal(avaliar(entrada('git status', raiz)).codigo, CODIGO_LIBERA);
  assert.equal(avaliar(entrada('./gradlew pesagemavulsa', raiz)).codigo, CODIGO_LIBERA);
});

test('projeto que não declara o Tipo é liberado', () => {
  const raiz = criarProjeto({ declaraTipo: false });
  gravarJava(raiz);
  assert.equal(avaliar(entrada('git commit -m x', raiz)).codigo, CODIGO_LIBERA);
});

test('sem .java alterado, o commit é liberado', () => {
  const raiz = criarProjeto();
  fs.writeFileSync(path.join(raiz, 'LEIAME.md'), 'x\n');
  assert.equal(avaliar(entrada('git commit -m x', raiz)).codigo, CODIGO_LIBERA);
});

test('.java alterado sem relatório bloqueia o commit', () => {
  const raiz = criarProjeto();
  gravarJava(raiz);
  const resultado = avaliar(entrada('git add -A && git commit -m x', raiz));
  assert.equal(resultado.codigo, CODIGO_BLOQUEIO);
  assert.match(resultado.mensagem, /sankhya-conduzir-desenvolvimento/);
});

test('relatório mais novo que o .java libera o commit', () => {
  const raiz = criarProjeto();
  const java = gravarJava(raiz);
  const agora = Date.now();
  definirMtime(java, agora - UM_MINUTO_MS);
  gravarRelatorio(raiz, agora);
  assert.equal(avaliar(entrada('git commit -m x', raiz)).codigo, CODIGO_LIBERA);
});

test('relatório mais antigo que o .java bloqueia o commit', () => {
  const raiz = criarProjeto();
  const java = gravarJava(raiz);
  const agora = Date.now();
  gravarRelatorio(raiz, agora - UM_MINUTO_MS);
  definirMtime(java, agora);
  assert.equal(avaliar(entrada('git commit -m x', raiz)).codigo, CODIGO_BLOQUEIO);
});

test('git tag para listar é liberado e para criar é bloqueado', () => {
  const raiz = criarProjeto();
  gravarJava(raiz);
  assert.equal(avaliar(entrada('git tag', raiz)).codigo, CODIGO_LIBERA);
  assert.equal(avaliar(entrada('git tag -l "v1*"', raiz)).codigo, CODIGO_LIBERA);
  assert.equal(avaliar(entrada('git tag -a v1.0.5 -m x', raiz)).codigo, CODIGO_BLOQUEIO);
});

test('git -C aponta para outro projeto', () => {
  const raiz = criarProjeto();
  gravarJava(raiz);
  const fora = fs.mkdtempSync(path.join(os.tmpdir(), 'gate-fora-'));
  assert.equal(avaliar(entrada(`git -C "${raiz}" commit -m x`, fora)).codigo, CODIGO_BLOQUEIO);
});

test('arquivo marcador libera uma vez e é consumido', () => {
  const raiz = criarProjeto();
  gravarJava(raiz);
  const marcador = path.join(raiz, '.git', 'pular-review');
  fs.writeFileSync(marcador, '');
  assert.equal(avaliar(entrada('git commit -m x', raiz)).codigo, CODIGO_LIBERA);
  assert.equal(fs.existsSync(marcador), false);
  assert.equal(avaliar(entrada('git commit -m x', raiz)).codigo, CODIGO_BLOQUEIO);
});

test('entrada inválida nunca bloqueia', () => {
  assert.equal(avaliar(null).codigo, CODIGO_LIBERA);
  assert.equal(avaliar({}).codigo, CODIGO_LIBERA);
  assert.equal(avaliar(entrada('git commit -m x', path.join(os.tmpdir(), 'nao-existe-xyz'))).codigo, CODIGO_LIBERA);
});

test('execução como hook: stdin com JSON bloqueia com código 2 e mensagem no stderr', () => {
  const raiz = criarProjeto();
  gravarJava(raiz);
  const resultado = spawnSync('node', [path.join(__dirname, 'gate-review.js')], {
    input: JSON.stringify(entrada('git commit -m x', raiz)),
    encoding: 'utf8',
  });
  assert.equal(resultado.status, CODIGO_BLOQUEIO);
  assert.match(resultado.stderr, /review/i);
});

test('execução como hook: stdin lixo sai com código 0', () => {
  const resultado = spawnSync('node', [path.join(__dirname, 'gate-review.js')], { input: 'nao e json', encoding: 'utf8' });
  assert.equal(resultado.status, CODIGO_LIBERA);
});

test('execução como hook: commit liberado com README defasado sai com 0 e o aviso do gate-readme no stdout', () => {
  const raiz = criarProjeto();
  const pasta = path.join(raiz, 'docs', 'arquitetura');
  fs.mkdirSync(pasta, { recursive: true });
  fs.writeFileSync(path.join(pasta, 'arquitetura-pedido.html'), '<html>v1</html>');
  const resultado = spawnSync('node', [path.join(__dirname, 'gate-review.js')], {
    input: JSON.stringify(entrada('git commit -m x', raiz)),
    encoding: 'utf8',
  });
  assert.equal(resultado.status, CODIGO_LIBERA);
  assert.match(JSON.parse(resultado.stdout).hookSpecificOutput.additionalContext, /README/);
});

test('a mensagem de bloqueio lista só os arquivos pendentes, com limite', () => {
  const raiz = criarProjeto();
  for (let i = 1; i <= 12; i++) gravarJava(raiz, `Classe${i}.java`);
  const { mensagem } = avaliar(entrada('git commit -m x', raiz));
  assert.match(mensagem, /12 arquivo\(s\)/);
  assert.match(mensagem, /- Java\/src\/Classe1\.java/);
  assert.match(mensagem, /- e mais 2/);
  const itens = mensagem.split('\n').filter((linha) => linha.startsWith('  - '));
  assert.equal(itens.length, 11, 'dez arquivos e a linha "e mais"');
});

// ── docs/entregas.md (Addon) ───────────────────────────────────────

const CABECALHO_ENTREGAS = '| Entrega | Data | Tipo | Versão | Escopo | Review (local) | Adiados abertos | Motivo |\n|---|---|---|---|---|---|---|---|\n';

function gravarEntregas(raiz, ...linhas) {
  const pasta = path.join(raiz, 'docs');
  fs.mkdirSync(pasta, { recursive: true });
  fs.writeFileSync(path.join(pasta, 'entregas.md'), `# Entregas\n\n${CABECALHO_ENTREGAS}${linhas.join('\n')}\n`);
}

const linhaEntrega = (tipo, versao, review = '2026-12-02_09-10.md') =>
  `| Entrega 1 | 02/12/2026 | ${tipo} | ${versao} | escopo 2 | ${review} | 0 | |`;

function mudarVersao(raiz, versao) {
  fs.writeFileSync(path.join(raiz, 'build.gradle'), `group = 'x'\nversion="${versao}"\n`);
}

test('Addon: versão nova do build.gradle sem entrega registrada bloqueia o commit', () => {
  const raiz = criarProjeto({ tipo: 'Addon', versao: '1.0.0' });
  mudarVersao(raiz, '1.0.1');
  const resultado = avaliar(entrada('git commit -am x', raiz));
  assert.equal(resultado.codigo, CODIGO_BLOQUEIO);
  assert.match(resultado.mensagem, /versão 1\.0\.1/);
  assert.match(resultado.mensagem, /entregas\.md/);
});

test('Addon: versão gerada para teste e não staged não bloqueia o commit de outros arquivos', () => {
  const raiz = criarProjeto({ tipo: 'Addon', versao: '1.0.0' });
  mudarVersao(raiz, '1.0.1');                         // o gerarAddon bumpou, mas a versão não vai no commit
  fs.writeFileSync(path.join(raiz, 'LEIAME.md'), 'x\n');
  git(raiz, 'add', 'LEIAME.md');
  assert.equal(avaliar(entrada('git commit -m doc', raiz)).codigo, CODIGO_LIBERA);
});

test('Addon: versão nova no stage sem entrega bloqueia, e git add na mesma linha conta como árvore inteira', () => {
  const raiz = criarProjeto({ tipo: 'Addon', versao: '1.0.0' });
  mudarVersao(raiz, '1.0.1');
  git(raiz, 'add', 'build.gradle');
  assert.equal(avaliar(entrada('git commit -m x', raiz)).codigo, CODIGO_BLOQUEIO, 'versão no stage');
  git(raiz, 'reset', '-q');
  assert.equal(avaliar(entrada('git add -A && git commit -m x', raiz)).codigo, CODIGO_BLOQUEIO, 'add na mesma linha');
  assert.equal(avaliar(entrada('git commit -m x', raiz)).codigo, CODIGO_LIBERA, 'versão fora do stage');
});

test('Addon: entrega, teste e ajuste urgente registrados liberam a versão nova', () => {
  for (const tipo of ['entrega', 'teste', 'ajuste urgente']) {
    const raiz = criarProjeto({ tipo: 'Addon', versao: '1.0.0' });
    mudarVersao(raiz, '1.0.1');
    gravarEntregas(raiz, linhaEntrega(tipo, '1.0.1', tipo === 'ajuste urgente' ? 'pendente' : 'x.md'));
    assert.equal(avaliar(entrada('git commit -am x', raiz)).codigo, CODIGO_LIBERA, tipo);
  }
});

test('Addon: mudança no build.gradle que não é a versão não bloqueia', () => {
  const raiz = criarProjeto({ tipo: 'Addon', versao: '1.0.0' });
  fs.appendFileSync(path.join(raiz, 'build.gradle'), "description = 'novo'\n");
  assert.equal(avaliar(entrada('git commit -am x', raiz)).codigo, CODIGO_LIBERA);
});

test('Módulo Java: a versão do build.gradle não é conferida', () => {
  const raiz = criarProjeto({ tipo: 'Módulo Java', versao: '1.0.0' });
  mudarVersao(raiz, '1.0.1');
  assert.equal(avaliar(entrada('git commit -am x', raiz)).codigo, CODIGO_LIBERA);
});

test('ajuste urgente em curso dispensa o review, e o próximo commit fica bloqueado até a revisão', () => {
  const raiz = criarProjeto({ tipo: 'Addon', versao: '1.0.0' });
  gravarJava(raiz);
  mudarVersao(raiz, '1.0.1');
  gravarEntregas(raiz, linhaEntrega('ajuste urgente', '1.0.1', 'pendente'));
  assert.equal(avaliar(entrada('git add -A && git commit -m ajuste', raiz)).codigo, CODIGO_LIBERA, 'o commit do ajuste');

  git(raiz, 'add', '-A');
  git(raiz, 'commit', '-q', '-m', 'ajuste');
  fs.appendFileSync(path.join(raiz, 'LEIAME.md'), 'x\n');
  const seguinte = avaliar(entrada('git commit -am outro', raiz));
  assert.equal(seguinte.codigo, CODIGO_BLOQUEIO, 'o commit seguinte');
  assert.match(seguinte.mensagem, /ajuste urgente da versão 1\.0\.1/);

  gravarEntregas(raiz, linhaEntrega('ajuste urgente', '1.0.1', '2026-12-03_10-00.md'));
  assert.equal(avaliar(entrada('git commit -am revisado', raiz)).codigo, CODIGO_LIBERA, 'depois do review');
});

test('o arquivo marcador também libera o bloqueio de versão, uma vez', () => {
  const raiz = criarProjeto({ tipo: 'Addon', versao: '1.0.0' });
  mudarVersao(raiz, '1.0.1');
  fs.writeFileSync(path.join(raiz, '.git', 'pular-review'), '');
  assert.equal(avaliar(entrada('git commit -am x', raiz)).codigo, CODIGO_LIBERA);
  assert.equal(avaliar(entrada('git commit -am x', raiz)).codigo, CODIGO_BLOQUEIO);
});

// Commit de merge: o git regrava os arquivos trazidos e eles aparecem no status. O que veio
// idêntico de um dos lados do merge não é código novo da pessoa e não exige review.
function prepararMerge({ conflito }) {
  const raiz = criarProjeto();
  const arquivo = gravarJava(raiz);
  git(raiz, 'add', '-A');
  git(raiz, 'commit', '-q', '-m', 'base');
  const principal = git(raiz, 'rev-parse', '--abbrev-ref', 'HEAD').trim();

  git(raiz, 'checkout', '-q', '-b', 'feature');
  fs.writeFileSync(arquivo, 'class Exemplo { int doFeature; }\n');
  git(raiz, 'commit', '-q', '-am', 'feature');

  git(raiz, 'checkout', '-q', principal);
  if (conflito) {
    fs.writeFileSync(arquivo, 'class Exemplo { int doPrincipal; }\n');
    git(raiz, 'commit', '-q', '-am', 'principal');
  }
  try {
    git(raiz, 'merge', '--no-commit', '--no-ff', 'feature');
  } catch {
    // merge com conflito termina com código 1 e deixa o MERGE_HEAD
  }
  return { raiz, arquivo };
}

test('commit de merge sem conflito, com .java trazido pelo merge, é liberado', () => {
  const { raiz } = prepararMerge({ conflito: false });
  assert.equal(avaliar(entrada('git commit -m merge', raiz)).codigo, CODIGO_LIBERA);
});

test('commit de merge com conflito resolvido em conteúdo novo continua exigindo review', () => {
  const { raiz, arquivo } = prepararMerge({ conflito: true });
  fs.writeFileSync(arquivo, 'class Exemplo { int doFeature; int doPrincipal; }\n');
  git(raiz, 'add', '-A');
  assert.equal(avaliar(entrada('git commit -m merge', raiz)).codigo, CODIGO_BLOQUEIO);
});

test('conflito resolvido escolhendo um dos lados não exige review', () => {
  const { raiz, arquivo } = prepararMerge({ conflito: true });
  fs.writeFileSync(arquivo, 'class Exemplo { int doFeature; }\n');
  git(raiz, 'add', '-A');
  assert.equal(avaliar(entrada('git commit -m merge', raiz)).codigo, CODIGO_LIBERA);
});

test('fora de merge, o .java trazido por outro meio continua bloqueando', () => {
  const raiz = criarProjeto();
  gravarJava(raiz);
  assert.equal(avaliar(entrada('git commit -m x', raiz)).codigo, CODIGO_BLOQUEIO);
});
