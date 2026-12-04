// Testes do aviso de README defasado. Rodar: node --test hooks/gate-readme.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { avaliar } = require('./gate-readme.js');

const SCRIPT = path.join(__dirname, '..', 'skills', 'sankhya-arquitetura', 'scripts', 'readme_indice.py');

function git(cwd, ...args) {
  return execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', ...args], {
    cwd,
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'pipe'],
  });
}

function criarProjeto({ declaraTipo = true } = {}) {
  const raiz = fs.mkdtempSync(path.join(os.tmpdir(), 'gate-readme-'));
  git(raiz, 'init', '-q');
  fs.writeFileSync(path.join(raiz, 'CLAUDE.md'), declaraTipo ? '# Projeto\n\nTipo: Addon\n' : '# Projeto\n');
  return raiz;
}

function gravarArquitetura(raiz, conteudo = '<html>v1</html>') {
  const pasta = path.join(raiz, 'docs', 'arquitetura');
  fs.mkdirSync(pasta, { recursive: true });
  fs.writeFileSync(path.join(pasta, 'arquitetura-pedido.html'), conteudo);
}

const atualizarReadme = (raiz) =>
  execFileSync('python', ['-X', 'utf8', SCRIPT, 'atualizar', raiz, '--criar'], { stdio: 'ignore' });

const entrada = (comando, cwd) => ({ tool_name: 'Bash', tool_input: { command: comando }, cwd });

test('comando que não é commit não diz nada', () => {
  const raiz = criarProjeto();
  gravarArquitetura(raiz);
  assert.deepEqual(avaliar(entrada('git status', raiz)), {});
});

test('projeto que não declara o Tipo não diz nada', () => {
  const raiz = criarProjeto({ declaraTipo: false });
  gravarArquitetura(raiz);
  assert.deepEqual(avaliar(entrada('git commit -m x', raiz)), {});
});

test('sem documento a indexar não diz nada', () => {
  const raiz = criarProjeto();
  assert.deepEqual(avaliar(entrada('git commit -m x', raiz)), {});
});

test('documento sem README avisa e não bloqueia', () => {
  const raiz = criarProjeto();
  gravarArquitetura(raiz);
  const { aviso } = avaliar(entrada('git commit -m x', raiz));
  assert.match(aviso, /README\.md não existe/);
  assert.match(aviso, /skip-readme/);
});

test('README em dia não diz nada; documento regerado volta a avisar', () => {
  const raiz = criarProjeto();
  gravarArquitetura(raiz);
  atualizarReadme(raiz);
  assert.deepEqual(avaliar(entrada('git commit -m x', raiz)), {});
  gravarArquitetura(raiz, '<html>v2</html>');
  assert.match(avaliar(entrada('git commit -m x', raiz)).aviso, /regerado/);
});

test('[skip-readme] na mensagem silencia o aviso', () => {
  const raiz = criarProjeto();
  gravarArquitetura(raiz);
  assert.deepEqual(avaliar(entrada('git commit -m "chore: x [skip-readme]"', raiz)), {});
});

test('git -C aponta para outro projeto', () => {
  const raiz = criarProjeto();
  gravarArquitetura(raiz);
  const fora = fs.mkdtempSync(path.join(os.tmpdir(), 'gate-readme-fora-'));
  assert.match(avaliar(entrada(`git -C "${raiz}" commit -m x`, fora)).aviso, /README/);
});
