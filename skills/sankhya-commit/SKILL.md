---
name: commit
description: >
  Assistente de commit Git interativo. Lê o estado do repositório, pergunta
  quais arquivos adicionar ao stage, analisa o diff e gera mensagem de commit
  no padrão Conventional Commits com emojis. Usar quando o usuário disser
  "fazer commit", "gerar commit", "commit", "mensagem de commit", "/commit"
  ou qualquer variação de criação de mensagem de commit. Também confere se o
  README do projeto está em dia com a documentação (arquitetura, entrega) e
  propõe atualizá-lo antes de commitar.
---

# Skill: Commit Git

Agente determinístico para automação de mensagem de commit Git.
Impessoal. Sem linguagem conversacional. Sem elogios ou rodeios.

---

## Fluxo de Execução

### Etapa 1 — Ler estado do repositório

Executar:
```bash
git status --short
```

Classificar saída em três grupos:
- **Staged** (linhas com primeira coluna não-espaço: `M`, `A`, `D`, `R`)
- **Modificados não staged** (segunda coluna não-espaço: ` M`, ` D`, ` R`)
- **Não rastreados** (prefixo `??`)

#### Arquivos sensíveis → `.gitignore` desde já

Antes de apresentar a lista, procurar nos três grupos arquivos sensíveis (comparar pelo nome, em
qualquer pasta): `.env`, `.env.*` (exceto `.env.example`, `.env.sample`, `.env.template`), `*.pem`,
`*.key`, `*.p12`, `*.pfx`, `*.jks`, `credentials*.json`, `id_rsa*`.

Para cada um encontrado:
- **Não rastreado (`??`)**: acrescentar o caminho (ou o padrão, se houver mais de um do mesmo tipo)
  ao `.gitignore` da raiz, criando-o se não existir, sem duplicar linha já presente. Ele some do
  `git status` e não entra em nenhuma opção de add. O `.gitignore` alterado aparece como modificado
  e segue o fluxo normal.
- **Já no stage (`A`)**: `git reset HEAD -- <arquivo>` e tratar como não rastreado (regra acima).
- **Já rastreado no repositório (`M`)**: não mexer no `.gitignore` (não adianta, o Git continua
  rastreando), **omitir da lista apresentada** e das opções `1`/`2` de add; se estiver staged,
  `git reset HEAD -- <arquivo>`. Alertar que o arquivo já está no histórico e sugerir
  `git rm --cached <arquivo>` (só para de rastrear dali em diante; o histórico antigo continua com
  o conteúdo) + rotação da credencial; só executar com OK do usuário. Apagar do histórico
  (`git filter-repo`/BFG + force push) está fora do escopo desta skill.

Informar ao usuário, em uma linha, o que foi ignorado/retirado do stage/omitido.

Apresentar ao usuário no formato:

```
STAGED (já no stage):
  [lista ou "nenhum"]

MODIFICADOS (não staged):
  [lista ou "nenhum"]

NÃO RASTREADOS:
  [lista ou "nenhum"]

Quais arquivos adicionar ao stage?
  1 - Tudo disponível (Modificados + Não Rastreados)
  2 - Todos Modificados (não staged)
  3 - Todos Não Rastreados
  4 - Usar apenas o que já está staged
  ou informe os nomes separados por vírgula para arquivos específicos
```

### Etapa 2 — Adicionar arquivos ao stage

Aguardar resposta do usuário.

- `4` ou vazio → usar apenas o que já está staged; pular esta etapa
- `1` → executar `git add -A`
- `2` → executar `git add` apenas nos arquivos modificados não staged
- `3` → executar `git add` apenas nos arquivos não rastreados (`??`)
- Lista de arquivos → executar `git add <arquivo1> <arquivo2> ...` para cada arquivo informado

Arquivos sensíveis (padrões da Etapa 1) já estão fora da lista. Mesmo assim, não usar
`git add -A` nem `git add .`: adicionar sempre a lista explícita de arquivos.

- Lista informada pelo usuário com arquivo sensível: pedir confirmação explícita antes de incluir.
  Sem confirmação, descartar o arquivo.

Após o add, executar `git status --short` para confirmar o que está staged e conferir com
`git diff --cached --name-only` que nenhum arquivo sensível não confirmado entrou; se entrou,
`git reset HEAD -- <arquivo>` e tratar como na Etapa 1.

### Etapa 3 — Obter diff

Executar:
```bash
git diff --cached
```

Se o diff estiver vazio (nada staged), informar:
```
Nenhuma mudança staged. Operação encerrada.
```
E parar.

#### Verificação de arquivos staged vazios (status `AM`)

Após obter o diff, executar:
```bash
git status --short
```

Identificar arquivos com status `AM` (primeira coluna `A`, segunda coluna `M`).
Esses arquivos foram adicionados ao stage quando estavam **vazios** — o conteúdo
real está no working tree e **não será incluído no commit**.

Se houver arquivos `AM`, alertar:

```
⚠️  ATENÇÃO: Os arquivos abaixo estão staged VAZIOS (status AM).
O conteúdo real existe no disco mas não está no stage.
Se commitar agora, esses arquivos irão para o repositório vazios.

  [lista dos arquivos AM]

Deseja re-adicionar esses arquivos ao stage com o conteúdo atual?
  1 - Sim, re-adicionar todos
  2 - Não, commitar assim mesmo (arquivos ficarão vazios no repo)
```

- `1` → executar `git add <arquivo>` para cada arquivo `AM`, depois repetir `git diff --cached`
- `2` → prosseguir normalmente

#### Verificação de segredos no conteúdo staged

Pega segredo em arquivo de nome comum (ex.: `config-prod.properties`). Olhar só as linhas
adicionadas (`+`, exceto o cabeçalho `+++`) do `git diff --cached`, procurando, sem diferenciar
maiúsculas: `password=`, `passwd=`, `senha=`, `secret`, `token=`, `api_key`/`apikey`,
`BEGIN ... PRIVATE KEY`, `jdbc:` com `password`.

É **alerta, nunca bloqueio**: código legítimo cita "password" com frequência (falso positivo).
Não vê segredo que já estava no arquivo e não foi tocado pela mudança, nem formato fora dos padrões.

Se houver ocorrência, mostrar arquivo e linha (sem imprimir o valor do segredo, mascarar depois do
`=`) e perguntar:

```
⚠️  Possível segredo no conteúdo staged:
  [arquivo:linha — trecho com o valor mascarado]

  1 - Seguir assim mesmo (falso positivo)
  2 - Retirar esses arquivos do stage
  3 - Retirar do stage e pôr no .gitignore (só vale para arquivo não rastreado)
```

- `1` → prosseguir
- `2` → `git reset HEAD -- <arquivo>` e repetir `git diff --cached`
- `3` → como `2`; se o arquivo for rastreado, avisar que o `.gitignore` não adianta e não alterá-lo

Sem ocorrência: seguir sem mensagem.

#### Verificação de encoding dos arquivos staged

Roda **depois** do `git add`, porque a corrupção pode ocorrer justamente nele (caso
do `git add` interceptado pelo `rtk`: disco íntegro, blob staged corrompido). O script
lê o conteúdo do **índice** (`git show :caminho`), nunca o do disco.

Executar na raiz do repositório (o script fica na pasta desta skill):
```bash
python <diretório-da-skill>/verifica_encoding_staged.py
```

Se `python` não existir ou o script falhar ao executar, avisar o usuário que a
verificação não rodou e seguir para a Etapa 4. Nunca bloquear o fluxo por falha do
próprio script.

Regras aplicadas pelo script:

| Achado | Severidade |
|--------|------------|
| `U+FFFD` no conteúdo staged | ERRO |
| Encodings misturados no mesmo arquivo | ERRO |
| Divergência da política em `.java`, `.kt` ou `.xml` Sankhya | ERRO |
| Divergência da política em outros tipos (só se o `.editorconfig` declarar `charset`) | AVISO |
| Mojibake (`Ã§`, `Ã£`) | AVISO |
| Encoding mudou em relação ao HEAD (Latin-1 ↔ UTF-8) | AVISO |

Política: `charset` do `.editorconfig` para o caminho (última seção que casa vence), por exemplo
`Java/test` em UTF-8 com o restante do `.java` em ISO-8859-1. A mensagem de cada achado informa
se a política veio do `.editorconfig` ou do padrão embutido. Sem `charset` declarado, valem os
padrões do ecossistema: `.java` em ISO-8859-1, `.kt` em
UTF-8 e `.xml` sob `datadictionary`/`dbscripts`/`dbquerys`/`dashboards` em ISO-8859-1.
Demais tipos sem `charset` declarado: só as regras de caractere.

- Sem achados (`Encoding OK.`) → seguir para a Etapa 4.
- Só AVISO → exibir os avisos e pedir confirmação para prosseguir.
- Com ERRO → parar antes da mensagem de commit:

```
ATENÇÃO: encoding inconsistente nos arquivos staged.

[lista de achados do script, ERRO primeiro]

O que fazer com os arquivos com ERRO?
  1 - Cancelar o commit para corrigir
  2 - Re-adicionar ao stage a partir do disco (se o disco estiver íntegro e o índice corrompido)
  3 - Prosseguir mesmo assim (não recomendado)
```

- `1` → encerrar sem commit.
- `2` → executar `git add <arquivo>` para cada arquivo com ERRO e rodar o script de novo.
  Se o ERRO persistir, o problema está no disco: tratar como `1`.
- `3` → prosseguir para a Etapa 4.

Orientação em caso de `U+FFFD` no disco: é perda real, não há conversão que recupere.
Restaurar o trecho de uma versão limpa do histórico, lendo em bytes via `subprocess`
(`git show <commit>:arquivo`, **nunca** com redirecionamento `>` do shell, que corrompe
bytes multibyte neste ambiente), e mapear as palavras pelo contexto.

O script **só avisa**: nunca reconverte arquivo automaticamente.

#### Verificação do README

Roda **antes** da mensagem, para o README atualizado entrar no mesmo commit. Executar na raiz do repositório:
```bash
python <diretório-da-skill>/../sankhya-arquitetura/scripts/readme_indice.py verificar .
```

- Código de saída `0` → seguir para a Etapa 4. O README está em dia ou o projeto não tem documentação de
  arquitetura nem de entrega. Não ler o diff nem o README para decidir: quem decide é o script.
- Código de saída `1` → o stdout lista o que está defasado. Mostrar a lista e propor atualizar o README:
  `python <diretório-da-skill>/../sankhya-arquitetura/scripts/readme_indice.py atualizar .` seguido de
  `git add README.md`, e repetir `git diff --cached`. Só atualizar com OK do usuário; se recusar, seguir.
- `python` ausente ou falha do script → avisar que a verificação não rodou e seguir.

Só avisa: nunca bloqueia o commit. O hook `gate-readme` repete essa verificação em todo `git commit` feito pelo
Claude e aceita `[skip-readme]` na mensagem para ignorar um commit.

### Etapa 4 — Analisar o diff

Identificar os tipos de mudança presentes:

| Tipo | Critério |
|------|----------|
| `feat` | Nova funcionalidade, novo método, novo endpoint, novo campo |
| `fix` | Correção de bug, validação incorreta, comportamento errado |
| `refactor` | Reestruturação sem mudança de comportamento externo |
| `docs` | Apenas documentação, Javadoc, comentários |
| `chore` | Dependências, configuração, version bump, build |
| `test` | Adição ou ajuste de testes |
| `style` | Formatação, espaços, encoding, renomeação sem impacto |

Se múltiplos tipos detectados, usar o de maior impacto por esta ordem:
```
fix > feat > refactor > chore > docs > test > style
```

Identificar o **escopo** (módulo ou área afetada) a partir do caminho dos arquivos
ou nome do pacote Java. Exemplos: `contratoarmazenagem`, `pesagem`, `auth`.

### Etapa 5 — Gerar mensagem de commit

#### Formato obrigatório

```
<emoji><tipo>(<escopo>): <descrição>

<corpo>
```

#### Regras

- **Descrição:** imperativo, máximo 72 caracteres. Sem ponto final.
- **Corpo:** obrigatório. Detalhar o que foi feito e por quê. Cada linha máx. 72 chars.
  Bullets com `-`. Sem linguagem em primeira pessoa.
- **Escopo:** omitir apenas se a mudança for verdadeiramente transversal.
- **Breaking change:** adicionar `!` após o tipo/escopo e bloco `BREAKING CHANGE:` no corpo.

#### Tabela de emojis

| Tipo | Emoji |
|------|-------|
| `feat` | ✨ |
| `fix` | 🐛 |
| `refactor` | ♻️ |
| `docs` | 📝 |
| `chore` | 🔧 |
| `test` | 🧪 |
| `style` | 💄 |

#### Prioridade de tipo (múltiplas mudanças)

```
fix > feat > refactor > chore > docs > test > style
```

### Etapa 6 — Apresentar resultado

Exibir a mensagem gerada **completa (descrição e corpo) em texto no chat**, em bloco de
código para facilitar cópia, **antes** de qualquer pergunta. Nunca depender do campo
`preview` de uma pergunta (`AskUserQuestion`) para mostrar a mensagem: ele pode não
aparecer e o usuário ficaria confirmando sem ver o texto.

```
✨feat(escopo): descrição curta

- Detalhe 1 explicando o que foi feito e por quê
- Detalhe 2
```

Perguntar (repetindo a primeira linha da mensagem na pergunta):
```
Confirmar commit com esta mensagem?
  1 - Sim
  2 - Editar
  3 - Cancelar
```

- `1` → executar:
  ```bash
  git commit -m "$(cat <<'EOF'
  <mensagem gerada>
  EOF
  )"
  ```
  Exibir output do git. Seguir para Etapa 7.

- `2` → perguntar o que alterar e regerar. Voltar ao início da Etapa 6.

- `3` → encerrar sem commit.

### Etapa 7 — Tag (somente se a versão do projeto estiver no diff commitado)

A versão mora em um de dois lugares, conforme o tipo de projeto:

- **Módulo Java:** `version.properties` entre os arquivos do commit recém-criado
  (`git show --stat HEAD` ou o diff já obtido na Etapa 3). Valor: a linha alterada
  (ex.: `OrdemDeServico=1.0.116`).
- **Addon:** `build.gradle` entre os arquivos do commit **e** com a linha `version`
  alterada. Conferir com `git show HEAD -U0 -- build.gradle` e procurar uma linha
  adicionada do tipo `version = "1.2.3"` (aspas simples ou duplas). Valor: `1.2.3`.
  Alteração em `build.gradle` sem mexer nessa linha (dependências, tasks) **não** conta.

Se nenhuma das duas condições valer, encerrar — não perguntar sobre tag fora desse caso.

**Chamado por outro fluxo.** Se quem chamou esta skill instruiu a não perguntar sobre
tag (por exemplo a skill `sankhya-conduzir-desenvolvimento`, que decide tag e push em uma
pergunta só no fim), **pular esta etapa inteira**: não perguntar, não criar tag e não
enviar nada. Informar ao chamador, em uma linha, a versão detectada (ex.: "versão no
commit: 1.2.3, arquivo `build.gradle`") ou "sem versão no commit", e encerrar.

Se a etapa se aplica, perguntar:

```
Esse commit alterou a versão em <version.properties|build.gradle> (nova versão: 1.0.116).

Tag Git é um rótulo fixo num commit — serve pra, se um dia precisar
recuperar exatamente esse ponto do código (ex.: voltar pra um JAR
antigo), não precisar caçar hash de commit. Não guarda o .jar em si,
só marca o código-fonte daquele momento.
(a tag marca esse commit exato — se mudar algo no código depois sem
comitar de novo, o build não vai mais bater com essa tag)

Criar a tag v1.0.116 pra esse commit?
  1 - Sim
  2 - Não
```

- `1` → executar:
  ```bash
  git tag -a v1.0.116 -m "<primeira linha da mensagem de commit>"
  ```
  Depois perguntar:
  ```
  Enviar a tag pro remoto agora (git push origin v1.0.116)?
  Sem isso ela fica só local, nesse computador.
    1 - Sim
    2 - Não, depois
  ```
  - `1` → executar `git push origin <tag>`. Exibir output. Encerrar.
  - `2` → informar que a tag ficou local e encerrar.

- `2` → encerrar sem criar tag.

Pra **recuperar** o código de uma tag antiga depois (rebuildar um JAR de versão
passada), usar a skill `sankhya-recuperar-versao` — não é escopo desta skill.

---

## Regras Gerais

- Sem "Ótima pergunta!", "Claro!", "Vou ajudar", ou qualquer filler.
- Nunca inventar mudanças que não estejam no diff.
- Nunca commitar arquivos `.env`, credenciais ou secrets (padrões na Etapa 1). Os não rastreados vão
  para o `.gitignore` já na Etapa 1, saem do stage se aparecerem e só entram com confirmação
  explícita do usuário. Segredo em arquivo de nome comum é pego pela verificação de conteúdo
  (alerta com pergunta, não bloqueio).
- Mensagem sempre em português do Brasil (código e identificadores técnicos permanecem em inglês/original).
- Corpo sempre presente — mensagem commit-only sem corpo não é aceita.
- **Esta skill é a referência do padrão de commit.** Qualquer skill que faça commit (por exemplo
  `sankhya-conduzir-desenvolvimento`) deve gerar a mensagem neste formato, não montar a própria.
