// Hook PreToolUse (Bash), único dos gates de commit: quando libera, roda também o aviso do gate-readme.js.
// Bloqueia git commit e git tag em projeto Sankhya quando
//  1. há .java alterado sem um relatório de review mais novo em docs/reviews/;
//  2. (Addon) a versão do build.gradle mudou e docs/entregas.md não registra essa versão;
//  3. há um ajuste urgente com review pendente, de um commit anterior, em docs/entregas.md.
// No commit de um merge em andamento, o .java idêntico ao de um dos lados do merge não conta:
// veio de commits já existentes, não é código novo desta pessoa.
// Só age em projeto que declara "Tipo: Módulo Java" ou "Tipo: Addon" no CLAUDE.md.
// Nunca atrapalha o fluxo por erro próprio: qualquer falha inesperada libera.
//
// Saída de emergência (vale uma vez): criar o arquivo .git/pular-review no projeto.
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const CODIGO_LIBERA = 0;
const CODIGO_BLOQUEIO = 2;
const PASTA_RELATORIOS = path.join('docs', 'reviews');
const MARCADOR_PULAR = 'pular-review';
const EXTENSAO_REVISADA = '.java';
const ARQUIVOS_DO_TIPO = ['CLAUDE.md', 'CLAUDE.local.md'];
const ARQUIVO_ENTREGAS = path.join('docs', 'entregas.md');
const MAX_ARQUIVOS_LISTADOS = 10;
const TIPO_AJUSTE_URGENTE = 'ajuste urgente';
const REVIEW_PENDENTE = 'pendente';

const RE_TIPO = /^\s*[*_]*tipo[*_]*\s*:\s*[*_]*\s*(m[oó]dulo java|add-?on)/im;
const RE_TIPO_ADDON = /^\s*[*_]*tipo[*_]*\s*:\s*[*_]*\s*add-?on/im;
const RE_VERSAO_ADICIONADA = /^\+\s*version\s*=\s*["']([^"']+)["']/m;
const RE_SEPARADOR_DE_TABELA = /^\|[\s|:-]+$/;
const OPCOES_GIT = String.raw`(?:\s+(?:-C\s+("[^"]+"|'[^']+'|\S+)|-c\s+\S+|--no-pager))*`;
const RE_COMMIT = new RegExp(String.raw`\bgit\b${OPCOES_GIT}\s+commit\b`);
const RE_TAG = new RegExp(String.raw`\bgit\b${OPCOES_GIT}\s+tag\b([^|;&\n]*)`);
const RE_ADD = new RegExp(String.raw`\bgit\b${OPCOES_GIT}\s+add\b`);
const RE_COMMIT_COM_TODOS = /\bcommit\b[^|;&\n]*\s(?:-[a-zA-Z]*a[a-zA-Z]*|--all)(?:\s|$)/;
const RE_TAG_SOMENTE_LEITURA = /(^|\s)(-l|--list|-d|--delete|-v|--verify)(\s|$)/;

const liberar = () => ({ codigo: CODIGO_LIBERA, mensagem: '' });

function pastaAlvo(comando, cwd) {
  const pedido = /\bgit\b(?:\s+(?:-c\s+\S+|--no-pager))*\s+-C\s+("[^"]+"|'[^']+'|\S+)/.exec(comando);
  if (!pedido) return cwd;
  return path.resolve(cwd, pedido[1].replace(/^["']|["']$/g, ''));
}

function ehCommitOuTagDeCriacao(comando) {
  if (RE_COMMIT.test(comando)) return true;
  const tag = RE_TAG.exec(comando);
  if (!tag) return false;
  const argumentos = tag[tag.length - 1].trim();
  return argumentos !== '' && !RE_TAG_SOMENTE_LEITURA.test(argumentos);
}

function git(cwd, ...args) {
  return execFileSync('git', args, { cwd, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] });
}

function raizDoProjeto(cwd) {
  return path.resolve(git(cwd, 'rev-parse', '--show-toplevel').trim());
}

function declaraTipo(raiz) {
  return ARQUIVOS_DO_TIPO.some((nome) => {
    const arquivo = path.join(raiz, nome);
    return fs.existsSync(arquivo) && RE_TIPO.test(fs.readFileSync(arquivo, 'utf8'));
  });
}

const declaraAddon = (raiz) =>
  ARQUIVOS_DO_TIPO.some((nome) => {
    const arquivo = path.join(raiz, nome);
    return fs.existsSync(arquivo) && RE_TIPO_ADDON.test(fs.readFileSync(arquivo, 'utf8'));
  });

const celulasDaLinha = (linha) => linha.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());

// Linhas da tabela de docs/entregas.md: { tipo, versao, review }, tudo em minúsculas.
function lerEntregas(raiz) {
  const arquivo = path.join(raiz, ARQUIVO_ENTREGAS);
  if (!fs.existsSync(arquivo)) return [];
  const linhas = fs.readFileSync(arquivo, 'utf8').split(/\r?\n/).map((l) => l.trim()).filter((l) => l.startsWith('|'));
  const posicaoCabecalho = linhas.findIndex((l) => /\btipo\b/i.test(l) && /vers[aã]o/i.test(l));
  if (posicaoCabecalho < 0) return [];
  const colunas = celulasDaLinha(linhas[posicaoCabecalho]).map((c) => c.toLowerCase());
  const coluna = (regex) => colunas.findIndex((c) => regex.test(c));
  const [iTipo, iVersao, iReview] = [coluna(/^tipo/), coluna(/^vers/), coluna(/^review/)];
  return linhas
    .slice(posicaoCabecalho + 1)
    .filter((l) => !RE_SEPARADOR_DE_TABELA.test(l))
    .map(celulasDaLinha)
    .map((c) => ({ tipo: (c[iTipo] || '').toLowerCase(), versao: c[iVersao] || '', review: (c[iReview] || '').toLowerCase() }));
}

// Versão do build.gradle que vai entrar no commit (o gerarAddon reescreve a linha). Uma versão
// alterada na árvore de trabalho e não staged não conta: gerar o addon para testar e não commitar a
// versão é o uso normal. Só vale a árvore inteira quando o comando adiciona ao stage ou usa commit -a.
function versaoNoCommit(raiz, incluiNaoStaged) {
  try {
    const base = incluiNaoStaged ? ['diff', 'HEAD'] : ['diff', '--cached'];
    const diff = git(raiz, ...base, '-U0', '--', 'build.gradle');
    const achado = RE_VERSAO_ADICIONADA.exec(diff);
    return achado ? achado[1] : null;
  } catch {
    return null;
  }
}

// Formato -z: "XY caminho\0", e renomeações trazem o caminho de origem no registro seguinte.
function javaAlterados(raiz) {
  const registros = git(raiz, 'status', '--porcelain=v1', '-z', '--untracked-files=all').split('\0').filter(Boolean);
  const arquivos = [];
  for (let i = 0; i < registros.length; i++) {
    const situacao = registros[i].slice(0, 2);
    const caminho = registros[i].slice(3);
    if (/[RC]/.test(situacao)) i++;
    if (situacao.includes('D')) continue;
    if (caminho.toLowerCase().endsWith(EXTENSAO_REVISADA)) arquivos.push(path.join(raiz, caminho));
  }
  return arquivos.filter((arquivo) => fs.existsSync(arquivo));
}

const caminhoRelativo = (raiz, arquivo) => path.relative(raiz, arquivo).split(path.sep).join('/');

function hashNoCommit(raiz, referencia, arquivo) {
  try {
    return git(raiz, 'rev-parse', `${referencia}:${caminhoRelativo(raiz, arquivo)}`).trim();
  } catch {
    return null;
  }
}

function mergeEmAndamento(raiz) {
  try {
    git(raiz, 'rev-parse', '-q', '--verify', 'MERGE_HEAD');
    return true;
  } catch {
    return false;
  }
}

// Em merge, o git regrava os arquivos trazidos e o status os lista, mesmo já revisados na outra
// branch. Só fica o que difere de HEAD e de MERGE_HEAD: conflito resolvido ou combinado com conteúdo novo.
function comConteudoNovoNoMerge(raiz, arquivos) {
  if (!mergeEmAndamento(raiz)) return arquivos;
  return arquivos.filter((arquivo) => {
    const hashAtual = git(raiz, 'hash-object', '--', arquivo).trim();
    return hashAtual !== hashNoCommit(raiz, 'HEAD', arquivo) && hashAtual !== hashNoCommit(raiz, 'MERGE_HEAD', arquivo);
  });
}

function relatorioMaisRecenteMs(raiz) {
  const pasta = path.join(raiz, PASTA_RELATORIOS);
  if (!fs.existsSync(pasta)) return 0;
  return fs
    .readdirSync(pasta)
    .filter((nome) => nome.endsWith('.md'))
    .reduce((maior, nome) => Math.max(maior, fs.statSync(path.join(pasta, nome)).mtimeMs), 0);
}

function consumirMarcador(raiz) {
  const marcador = path.join(raiz, '.git', MARCADOR_PULAR);
  if (!fs.existsSync(marcador)) return false;
  fs.unlinkSync(marcador);
  return true;
}

function listaDeArquivos(raiz, arquivos) {
  const relativos = arquivos.map((a) => path.relative(raiz, a).split(path.sep).join('/'));
  const mostrados = relativos.slice(0, MAX_ARQUIVOS_LISTADOS).map((a) => `  - ${a}`);
  const resto = relativos.length - MAX_ARQUIVOS_LISTADOS;
  return [...mostrados, ...(resto > 0 ? [`  - e mais ${resto}`] : [])].join('\n');
}

function mensagemDeBloqueio(raiz, arquivos, relatorioMs) {
  const ultimo = relatorioMs ? new Date(relatorioMs).toLocaleString('pt-BR') : 'nenhum';
  return (
    `Bloqueado: ${arquivos.length} arquivo(s) ${EXTENSAO_REVISADA} alterado(s) sem review atualizado (último relatório: ${ultimo}). ` +
    `O review é só destes arquivos:\n${listaDeArquivos(raiz, arquivos)}\n` +
    `Faça o fechamento com /sankhya:sankhya-conduzir-desenvolvimento antes de commitar ou criar tag. ` +
    `Para pular uma única vez, crie o arquivo .git/${MARCADOR_PULAR} no projeto.`
  );
}

const mensagemSemEntrega = (versao) =>
  `Bloqueado: a versão ${versao} do addon (build.gradle) não tem entrega registrada em ${ARQUIVO_ENTREGAS}. ` +
  `Faça a Entrega com /sankhya:sankhya-conduzir-desenvolvimento antes de commitar (versão de teste ou ajuste urgente também se registram lá). ` +
  `Para pular uma única vez, crie o arquivo .git/${MARCADOR_PULAR} no projeto.`;

const mensagemAjustePendente = (versao) =>
  `Bloqueado: o ajuste urgente da versão ${versao} está com o review pendente em ${ARQUIVO_ENTREGAS}. ` +
  `Faça o review do ajuste com /sankhya:sankhya-conduzir-desenvolvimento e atualize a linha antes de commitar. ` +
  `Para pular uma única vez, crie o arquivo .git/${MARCADOR_PULAR} no projeto.`;

const bloquear = (mensagem) => ({ codigo: CODIGO_BLOQUEIO, mensagem });

// Primeira regra violada, ou null. O ajuste urgente em curso (versão nova com linha pendente)
// dispensa o review deste commit, que fica registrado como dívida e bloqueia o próximo.
function motivoDeBloqueio(raiz, comando) {
  const entregas = lerEntregas(raiz);
  const incluiNaoStaged = RE_ADD.test(comando) || RE_COMMIT_COM_TODOS.test(comando);
  const versaoNova = declaraAddon(raiz) && RE_COMMIT.test(comando) ? versaoNoCommit(raiz, incluiNaoStaged) : null;
  const ajustePendente = (e) => e.tipo === TIPO_AJUSTE_URGENTE && e.review.includes(REVIEW_PENDENTE);

  const antigo = entregas.find((e) => ajustePendente(e) && e.versao !== versaoNova);
  if (antigo) return mensagemAjustePendente(antigo.versao);
  if (versaoNova && !entregas.some((e) => e.versao === versaoNova)) return mensagemSemEntrega(versaoNova);
  if (versaoNova && entregas.some((e) => ajustePendente(e) && e.versao === versaoNova)) return null;

  const alterados = comConteudoNovoNoMerge(raiz, javaAlterados(raiz));
  if (alterados.length === 0) return null;
  const fonteMaisNovaMs = Math.max(...alterados.map((arquivo) => fs.statSync(arquivo).mtimeMs));
  const relatorioMs = relatorioMaisRecenteMs(raiz);
  if (relatorioMs >= fonteMaisNovaMs) return null;
  return mensagemDeBloqueio(raiz, alterados, relatorioMs);
}

function avaliar(entrada) {
  try {
    const comando = entrada && entrada.tool_input && entrada.tool_input.command;
    if (typeof comando !== 'string' || !ehCommitOuTagDeCriacao(comando)) return liberar();

    const raiz = raizDoProjeto(pastaAlvo(comando, entrada.cwd || process.cwd()));
    if (!declaraTipo(raiz)) return liberar();

    const motivo = motivoDeBloqueio(raiz, comando);
    if (!motivo || consumirMarcador(raiz)) return liberar();
    return bloquear(motivo);
  } catch {
    return liberar();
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
      process.exit(CODIGO_LIBERA);
    }
    const { codigo, mensagem } = avaliar(entrada);
    if (mensagem) process.stderr.write(mensagem + '\n');
    if (codigo === CODIGO_LIBERA) avisarReadmeDefasado(entrada);
    process.exit(codigo);
  });
}

// Um hook só para os dois gates: um node por Bash, não dois. Require aqui porque gate-readme requer este módulo.
function avisarReadmeDefasado(entrada) {
  const { aviso } = require('./gate-readme.js').avaliar(entrada);
  if (!aviso) return;
  process.stdout.write(
    JSON.stringify({
      systemMessage: aviso,
      hookSpecificOutput: { hookEventName: 'PreToolUse', additionalContext: aviso },
    }) + '\n',
  );
}

if (require.main === module) executarComoHook();

module.exports = { avaliar, RE_COMMIT, pastaAlvo, raizDoProjeto, declaraTipo };
