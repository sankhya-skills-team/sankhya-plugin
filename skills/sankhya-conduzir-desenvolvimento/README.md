# sankhya-conduzir-desenvolvimento

Skill para Claude Code que **conduz o desenvolvimento de uma demanda Sankhya em fases**, uma fase por execução, e garante o code review antes de mesclar e de entregar ao cliente.

## O que esta skill faz

- Lê o escopo aprovado e aponta lacunas; chama o `sankhya-orchestrator-agent-dev` para o plano, com as horas aprovadas como orçamento (sem reestimar)
- Cada fase em uma branch própria (`feature/f<n>-<slug>`, ou o prefixo do plano), delegando ao especialista do plano
- **Code review obrigatório quando há `.java`**, sempre pelo agent `code-review-orchestrator` (cinco revisores, em primeiro plano, sem espera em ciclo; se ele falhar duas vezes, a skill chama os revisores direto e grava o relatório). O escopo é **só o que a pessoa alterou** (árvore de trabalho e commits da branch desde o `merge-base`), sem refatoração mecânica; acima de 25 arquivos a skill pergunta antes de revisar; os dependentes diretos vão como contexto
- Resolução dos achados e **ledger de adiados** (`docs/adiados-review.md`); o relatório de review fica local (a skill acrescenta `docs/reviews/` ao `.gitignore`)
- Resumo da fase no registro de decisões, commit (com a lista de arquivos perguntada), merge `--no-ff` na base e atualização do card (Satori, opcional)
- **Documento de entrega por fase ou só no final**, decidido no planejamento: por fase, o rascunho (sem versão) ganha o que cada fase entrega, em HTML ou DOCX
- **Documento de arquitetura (HTML) da rotina** (opcional): na Entrega e no Encerramento, gera o mapa técnico a partir do `docs/arquitetura/processo.<rotina>.json` já revisado, com a skill `sankhya-arquitetura`. Ao fechar uma fase, só avisa quando os arquivos **da própria fase** caem no escopo de uma rotina; nunca olha o histórico da base
- **Entrega** (antes de gerar o pacote para o cliente): adiados abertos, review do que mudou desde a entrega anterior, registro em `docs/entregas.md`, commit e push
- **Ajuste** do que o cliente já usa, com **ajuste urgente** declarado (motivo registrado e review obrigatório no próximo commit)
- **Encerramento** depois do aceite: documento final, merge na branch de entrega, push e card

## Quando acionar

Só manualmente, digitando o comando **no início da mensagem**:

```
/sankhya:sankhya-conduzir-desenvolvimento <caminho do escopo> <horas>h
/sankhya:sankhya-conduzir-desenvolvimento            (continua o plano, entrega, ajuste ou encerramento)
```

## Configuração no `CLAUDE.md` do projeto

`Tipo:` (Módulo Java ou Addon), `Base:` e `Entrega:` (a `Base` é achada ignorando maiúsculas quando não declarada), `Fluxo de branch:`, `Plano:`, `Registro de decisões:`, `Documento de entrega:` (`por fase, HTML`, `por fase, DOCX` ou `no final`) e, no modo antigo de evidências em `.md` e imagens, `Evidências:`. Sem `Tipo:`, a skill pergunta uma vez e oferece criar o arquivo.

## Arquivos que a skill mantém

- `docs/entregas.md` (versionado): uma linha por entrega, versão de teste ou ajuste urgente. O commit que introduziu a linha é o marco do delta da próxima entrega (sem tag)
- `docs/adiados-review.md` (versionado): achados adiados do review, com situação (Aberto, Resolvido, Aceito, Fora desta entrega)
- Pasta de arquitetura (versionada; `docs/arquitetura/` no Addon, `Documentacao/arquitetura/` no Módulo Java): `processo.<rotina>.json` por rotina e o HTML gerado
- `docs/entrega/<rotina>/` (versionado, no modo por fase): texto do documento de entrega, um arquivo por fase

## Hook

O `gate-review` (em `hooks/`) bloqueia `git commit` e `git tag` quando há `.java` alterado sem review atualizado (a mensagem lista os arquivos; no commit de merge, o que veio idêntico de um dos lados não conta), quando em Addon a versão do `build.gradle` não está registrada em `docs/entregas.md`, ou quando há ajuste urgente com review pendente de um commit anterior.

## Estado de validação

Validada em projeto **Addon**. O caminho de **Módulo Java** (JAR, `inc-`, `version.properties`, tag) ainda não foi exercitado de ponta a ponta: relatar qualquer comportamento diferente do descrito. As partes da Entrega, do ajuste e do documento por fase são novas e ainda sem uso em projeto real.

## Estrutura da skill

```
sankhya-conduzir-desenvolvimento/
├── SKILL.md      Instruções da skill (carregadas pelo Claude Code)
└── README.md     Este arquivo
```
