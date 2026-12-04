---
name: sankhya-doc-entrega
description: >
  Esta skill deve ser utilizada quando o usuário quiser "gerar documento de entrega",
  "criar documento de entrega de desenvolvimento", "documentar módulo do addon",
  "gerar .html de entrega", "gerar .docx de entrega", "documentar o que foi entregue",
  "gerar documentação Sankhya", ou qualquer variação de geração automática de documento
  de entrega para projetos Java Sankhya OM. Gera em dois formatos, à escolha do usuário:
  HTML interativo (colapsáveis, homologação com evidências, checklist de deploy) ou
  DOCX Word (editável, com tabela de identificação e bloco de assinaturas). Também monta
  o documento por fase, como rascunho sem versão, quando a skill de condução do
  desenvolvimento pede ou o usuário diz "atualizar o rascunho do documento de entrega". Ao final, registra o documento no README do projeto.
---

# Gerador de Documento de Entrega de Desenvolvimento

Gera `{PASTA_DEMANDA}/Documentacao/Entrega - {NOME_CUSTOMIZACAO}.{html|docx}` a partir
da análise dos fontes Java de um módulo Sankhya OM, no design system Sankhya. Cobre as
duas famílias: **Addon Studio** (`@Service`, `@ActionButton`, `@Listener`, `@Job`,
`@BusinessRule`) e **Módulo Java** (`AcaoRotinaJava`, `EventoProgramavelJava`,
`ScheduledAction`, `Regra`).

Os dois formatos seguem o **modelo DS "Evidências de Entrega de Customização v.4"**, com
cores e tipografia do guia "Modelo de Documento Padrão Sankhya 2026":

> Capa · Controle do documento (com histórico de versões) · Sumário · 01 Identificação ·
> 02 Objetivo · 03 Descrição das Personalizações · 04 Manual de Uso · 05 Homologação e
> Testes · 06 Treinamento e Suporte · 07 Anexos · 08 Prazo de Garantia · Assinaturas ·
> Contracapa

| Formato | Conteúdo |
|---|---|
| **HTML** (default) | Mesma estrutura, com capa e contracapa do modelo. Funcionalidades colapsáveis, homologação com marcação de status e evidências por imagem com legenda, checklist de deploy com persistência (em 07 Anexos), botão "Exportar com evidências" e botão "🖨️ Gerar PDF" |
| **DOCX** | Preenchido **sobre o próprio template** (`assets/modelo-entrega-v4.docx`): capa, cabeçalho, rodapé, sumário, estilos e fonte Work Sans embutida vêm do modelo. Evidências e checklist de deploy entram em 07 Anexos |

Ambos compartilham análise, escopo e histórico de versões. A diferença está apenas na
renderização final. Campo que o `dados.json` não informa sai com o placeholder
`< ... >` do modelo, para preenchimento manual. É o caso dos dados da homologação e do
treinamento, que o cliente completa depois.

## Como funciona

O trabalho de análise é seu; a renderização é dos scripts. Você coleta os inputs, lê os
fontes, monta um **`dados.json`** e chama:

```bash
python {SKILL_DIR}/scripts/gerar_html.py <dados.json>   # ou gerar_docx.py
```

O script cuida de versionamento, backup, histórico, paleta e logo. Ele imprime
`{"arquivo": ..., "versao": ..., "backup": ..., "evidencias_faltando": [...]}`.
**Nunca** monte HTML ou DOCX à mão.

---

## Documento por fase (rascunho)

Dois modos de uso, e a escolha é do projeto (a skill de condução grava no `CLAUDE.md`
a linha `Documento de entrega: por fase, <HTML|DOCX>` ou `no final`):

- **No final** (padrão): uma geração só, com todas as etapas abaixo.
- **Por fase**: a cada fase o documento ganha o que a fase entregou. Vale para Módulo
  Java e para Addon. Siga esta seção e consulte as etapas só para o que ela mandar.

**Onde fica cada coisa.** Uma pasta por documento (uma por rotina, se o addon tiver
documentos separados), por exemplo `docs/entrega/<rotina>/`:

| Arquivo | Conteúdo | No git? |
|---|---|---|
| `metadados.json` | Campos comuns (`parceiro`, `nome_customizacao`, `arquivo_saida`, `formato`, `pasta_evidencias`, classes ou pacotes que o documento cobre) | Sim |
| `fases/<fase>.json` | O que a fase acrescenta: `funcionalidades` (com `testes` e `classes`), `checklist_deploy`, `limitacoes_gerais`, `observacoes` | Sim, um arquivo por fase: dois devs não conflitam |
| Imagens de evidência | `pasta_evidencias` (por padrão `Documentacao/evidencias`) | Não: ficam locais |
| HTML ou DOCX gerado | `arquivo_saida` | Não no rascunho: é saída, qualquer um regera |

O texto fica versionado e as imagens, locais: perder a pasta local custa só as imagens.
Contatos e assinaturas do cliente não entram no `metadados.json`: perguntar na
finalização.

**A cada fase:**

1. Pasta nova: faça as perguntas da Etapa 1 **uma vez** e grave `metadados.json`, com o
   formato escolhido (`html` ou `docx`) e as classes ou pacotes que o documento cobre.
   Pasta existente: **não repita** as perguntas; o chamador informa a fase e as classes.
2. Analise **só as classes da fase** (Etapa 2 restrita à lista) e grave
   `fases/<fase>.json`. Fase nova entra no fim, porque o teste é achado pelo id
   `hom-fc<N>-<M>` (N-ésima funcionalidade, M-ésimo teste).
3. **Continue do arquivo anterior.** Se o HTML do documento já existe, rode antes:
   `python {SKILL_DIR}/scripts/importar_estado_html.py <pasta> <arquivo.html>`. Ele grava
   no `fases/*.json` o que a pessoa fez no navegador (status, imagens, legendas) e no
   `metadados.json` os itens do checklist marcados. Sem isso, regerar apaga o que foi
   feito no HTML. Não oriente o usuário a exportar: ele já sabe que o que adiciona precisa
   ser exportado e substituído no arquivo.
4. Monte e gere: `python {SKILL_DIR}/scripts/montar_dados.py <pasta> <scratchpad>/dados.json --rascunho`,
   depois o lint da Etapa 6.5 e `gerar_html.py` ou `gerar_docx.py` sobre esse `dados.json`.
   A saída traz `"versao": "rascunho"` e `"rascunho": true`.
5. Evidências da fase: Etapa 6.6, gravando na `pasta_evidencias` e declarando no
   `fases/<fase>.json`. O formato já foi decidido: **não pergunte de novo**.

**Rascunho não tem versão, backup nem histórico.** O arquivo é só reescrito. A versão
nasce quando o documento é **entregue ao cliente**: rode `montar_dados.py` **sem**
`--rascunho`; a geração sai como `1.0`, e dali em diante cada geração é uma versão nova,
com backup e histórico. Depois da primeira entrega o rascunho é recusado, para não
sobrescrever a versão do cliente.

**DOCX.** Não há como reimportar o que foi editado no Word. Avise **uma vez**, ao
escolher o formato, que edições feitas no Word antes da finalização se perdem a cada
fase. Se o arquivo estiver aberto no Word, o script para e pede para fechá-lo: repasse o
pedido ao usuário e rode de novo quando ele confirmar.

**Projeto que já registra evidências por fase em `.md` e imagens** (`docs/evidencias/`,
linha `Evidências:` do `CLAUDE.md`): não é preciso mudar o projeto. Para montar o
documento, use `python {SKILL_DIR}/scripts/importar_evidencias.py <INDEX.md>`: ele
converte as tabelas de cenários dos registros de fase em testes (o que não tem tabela sai
em `avisos`) e indica a pasta das imagens, que serve de `pasta_evidencias`.

---

## Etapa 0 — Pasta raiz e formato

Exiba o diretório atual e confirme:

> "A pasta raiz do projeto é `{cwd}`? Confirme ou informe o caminho correto."

Use a resposta como `PASTA_RAIZ`. Em seguida, use **uma única chamada `AskUserQuestion`**
com as perguntas de múltipla escolha:

| Pergunta | Opções | Variável |
|---|---|---|
| Formato do documento | `HTML interativo` (recomendado) / `DOCX Word` | `FORMATO` |
| Incluir bloco de homologação? | `Sim` (recomendado) / `Não` | `INCLUIR_HOMOLOGACAO` |
| Incluir bloco de assinaturas? | `Sim` / `Não` | `INCLUIR_ASSINATURAS` |
| Coletar as evidências de homologação agora? | `Sim, você coleta pelo navegador` / `Não, eu anexo depois` | `COLETAR_EVIDENCIAS` |

A última pergunta só aparece se `INCLUIR_HOMOLOGACAO` — sem cenários não há o que
evidenciar. `Sim` dispara a Etapa 6.6.

No DOCX o bloco de homologação vira tabela de cenários com coluna "Resultado" para
preenchimento manual — mantenha a pergunta nos dois formatos.

---

## Etapa 1 — Coleta de inputs

Faça as perguntas abertas em **uma única mensagem numerada** — não uma por vez.

> 1. Nome do cliente / parceiro?
> 2. ID da demanda (DEM-1234, chamado, ticket)? Responda `não` se não houver.
> 3. Nome da pasta da demanda no projeto? (ex.: `DEM-1234`)
> 4. Nome da customização entregue? (ex.: `Pesagem de Entrada`)
> 5. Caminho de acesso no sistema? (ex.: `Menu › Beneficiamento › BEN — Pesagem de Entrada`)
> 6. Pasta(s) com os `.java` deste documento, uma ou mais, relativas à raiz. Em addon com
>    mais de uma rotina, diga quais pacotes ou classes este documento cobre.
> 7. Documento de escopo funcional (`.docx`, `.pdf`, `.md`)? Responda `não` se não houver.
> 8. Quem desenvolveu? Se houve passagem de responsabilidade: `Dev A → Dev B (a partir da v1.1)`.
> 9. E-mail e telefone de contato do responsável (vão para o controle do documento e a contracapa)?
> 10. Quem solicitou a demanda na Sankhya (GP, analista, CS…) e quem foi o contato no parceiro?
> 11. Módulo / área do ERP onde fica a customização (ex.: `Financeiro`, `Beneficiamento`)?
> 12. Cidade para a linha de assinatura? Responda `não` para deixar em branco.
> 13. Agrupar as funcionalidades por **classe** (padrão) ou por **tela** (`menu.xml`)? Em
>     addon com muitas classes o cliente reconhece telas e rotinas, não classes: sugira tela.

O autor de cada versão no histórico é o último nome da resposta 8 (`Dev B`), sem o
parêntese.

Antes de prosseguir, **valide que cada pasta de `PASTA_FONTES` existe**
(`PASTA_RAIZ + '/' + resposta 6`). Se alguma não existir, pergunte de novo em vez de
seguir e falhar depois.

Se `INCLUIR_ASSINATURAS`, pergunte também as personas (uma por linha, `Nome — Função`).
Aceite lista vazia: os dois formatos caem nos cinco papéis do modelo (Líder do Projeto,
Gerente de Projetos — Sankhya, Desenvolvedor, Solicitante, Consultor).

Se o usuário já tiver os dados de treinamento (data, público, material, contato de
suporte) ou da homologação (responsável, data, resultado, pendências), registre. Não
insista: sem eles o modelo sai com os placeholders para o cliente preencher.

Se o documento já existe **e já foi entregue ao cliente** (há versão no histórico),
pergunte:

> "O que mudou nesta versão? Liste as alterações, uma por linha."

Guarde como `CHANGELOG` (lista de strings). Na primeira geração deixe vazio. Se o projeto
tem `docs/entregas.md`, proponha como resposta as linhas registradas desde a entrega
anterior e peça confirmação. Rascunho não tem changelog.

---

## Etapa 2 — Análise dos fontes Java

Leia **todos os `.java`** sob as pastas de `PASTA_FONTES` recursivamente (Glob + Read), ou,
quando o documento cobre só alguns pacotes ou classes (ou no modo por fase), **só esses**.
Em regeração, releia as classes alteradas desde a geração anterior e aproveite o resto
dos arquivos de fase. O módulo pode
ser **Addon Studio** (classes anotadas) ou **Módulo Java** (classes que implementam as
interfaces do MGE) — documente as duas famílias, que convivem no mesmo repositório.
Classifique conforme `references/analise-fontes.md`:

| Addon Studio | Módulo Java | `tipo` |
|---|---|---|
| `@ActionButton` | `AcaoRotinaJava` | `acao` |
| `@Service` | — | `servico` |
| `@Listener` | `EventoProgramavelJava` | `evento` |
| `@Job` | `ScheduledAction` | `job` |
| `@BusinessRule` | `Regra` / `RegraNegocioJava` | `regra` |
| — | Classes com `CustomModuleLoader` | External — **não geram entrada**, viram observação de arquitetura |

**Granularidade do `@Service`:** a classe anotada costuma ser uma borda fina que só
roteia (dezenas de métodos de uma linha). A entrada em `funcionalidades` é o **serviço de
aplicação** que carrega a lógica — um por domínio de negócio —, e os métodos que ele
expõe viram `passos`. Sem essa camada, agrupe as operações da borda por domínio. As
demais anotações seguem a regra normal: uma classe, uma entrada.

**Agrupar por tela (resposta 13).** Em vez de uma entrada por classe, monte uma entrada
por **tela ou rotina** do `menu.xml` que o documento cobre: o `titulo` é o nome da tela,
os `passos` descrevem o fluxo do ponto de vista de quem opera, e as classes que a
sustentam entram em `classes` (lista de nomes simples, impressa como "Classes
envolvidas"). Quem decide quais classes pertencem a cada tela é o usuário: o `menu.xml`
não amarra a classe à tela, então confirme a lista em vez de adivinhar. As classes que
nenhuma tela usa (Listener, Job) viram entradas próprias.

Para cada classe não-External (ou tela, se agrupar por tela), monte uma entrada em
`funcionalidades`:

- `titulo` — nome funcional descritivo (sem SQL, sem nome de tabela)
- `tipo` — conforme a tabela acima
- `icone` — emoji representativo do comportamento
- `passos` — lista de strings, fluxo em linguagem funcional
- `obs` — pré-condições, perfis, alçadas (vazio se não houver). Vira a caixa OBSERVAÇÃO
- `dicas` — lista de dicas de uso para quem opera (vazio se não houver; não invente)
- `limitacoes` — bloqueios `MGEModelException`, restrições (vazio se não houver)
- `tipo_acesso` — `relatorio` | `tela` | `dashboard` | `""` (dispara aviso de perfis)

**Ordenação:** ações → serviços → eventos → jobs → regras.

**`tipo_acesso`:** título contém "relatório"/"report" ou há `.jrxml` associado →
`relatorio`; tela adicional → `tela`; dashboard → `dashboard`; senão `""`. Pode ser
complementado no drill-down da Etapa 3.

Monte também `objetivo` (2–3 frases sobre o que o módulo entrega ao negócio) e
`limitacoes_gerais` (lista de limitações globais). O `objetivo` entra em **03 Descrição da
customização**. A seção 02 Objetivo tem texto fixo do modelo, igual em toda entrega.

Junte as permissões do módulo (perfis, `<acesso>` do `menu.xml`) em `permissoes`, texto
de uma linha. Vai para "Permissões necessárias" em 04.

**Escreva já no registro certo:** `references/linguagem.md`. Vale tanto para traduzir
o código em linguagem de negócio quanto para não deixar marca de texto gerado por IA.
Corrigir na Etapa 6.5 custa mais caro do que escrever certo aqui.

### Slots de teste

Se `INCLUIR_HOMOLOGACAO`, extraia por classe:

| Slot | Origem no fonte |
|---|---|
| `mensagem_bloqueio` | string literal do `throw new MGEModelException("...")`. Havendo vários, use o principal |
| `condicao_invalida` | condição que dispara o bloqueio (status ≠ "A", campo nulo, …) |
| `condicao_valida` | inverso lógico da anterior |
| `resultado_principal` | o que o código persiste ou retorna com sucesso |
| `perfil` | perfil/permissão exigido; `"não identificado"` se ausente |

Slot não identificável → `"não identificado"`. **Nunca inventar.**

---

## Etapa 3 — Scan de artefatos de deploy

### 3.1 Metadados do Javadoc

Extraia de cada `.java` o bloco `Configuracao no Sankhya:`:

```java
/**
 * Acao "Nome Exibido no Sankhya" da tela ENTIDADE.
 *
 * Configuracao no Sankhya:
 *   Entidade: ENTIDADE
 *   Tipo: AcaoRotinaJava
 *   Classe: br.com.sankhya...
 */
```

Capture o **nome exibido** (string entre aspas na primeira linha) e os pares
chave-valor. Bloco ausente → campos vazios, complementados no drill-down (3.4).

**No Addon Studio o registro está no código, não na tela do Sankhya.** Em vez do bloco de
Javadoc, leia as próprias anotações: `@Service(serviceName)` dá o nome do bean,
`@ActionButton("...")` o rótulo do botão, `@Listener(instanceNames)` a entidade
observada. Não pergunte ao usuário o que a anotação já responde.

E leia `datadictionary/menu.xml` (**ISO-8859-1**): `<nativeFolder resourceId>` mais
`<ui description>` formam o `caminho_sistema`, e cada `<acesso description="...">` é uma
permissão do módulo — a resposta de "quais perfis têm acesso".

### 3.2 Arquivos de deploy

O layout depende da família. Rode os dois conjuntos de glob e use o que existir:

| Módulo Java | Addon Studio |
|---|---|
| `{PASTA_DEMANDA}/Telas Adicionais/**/*.zip` | `datadictionary/**/*.xml` (tabelas e menu) |
| `{PASTA_DEMANDA}/Objetos de Banco/**/*.sql` | `dbscripts/**/*.{xml,sql}` |
| `dist/**/*.jar` | `build/dist/**/*.jar` · `vc/**/*.war` |
| `dist/Dashboards/**/*.zip` | `dashboards/**/*.zip` |

No addon, cada `<table name="...">` do `datadictionary/` é uma tabela que o módulo cria:
entra no checklist como pré-requisito. Ignore os JARs de terceiros que vêm junto no
`build/dist/lib/` (`sdk-sankhya.jar`, `studio-annotations.jar`, `addon-module.jar`) —
o artefato entregue é o JAR do módulo e o `.war` da tela.

### 3.3 Parâmetros TSIPAR

Grep por `TSIPAR` nos `.sql` e `.java`. Extraia os nomes únicos entre aspas
(ex.: `'PROTEGE_ALIQ'`).

### 3.4 Checklist interativo

Apresente a lista detectada numerada, separando **Pré-requisitos** (antes do deploy) de
**Pós-deploy** (após o JAR no servidor), e pergunte:

> "Deseja detalhar ou ajustar algum item? (`1,3` / `todos` / `ok`)"

Para cada item selecionado:

| Tipo | Perguntas |
|---|---|
| `tela_adicional` | Campos adicionais a documentar? Dependência de outra tela? Qual entrada em `funcionalidades` esta tela representa? |
| `parametro` | Descrição, tipo (texto/número/data), valor padrão? |
| `script_sql` | Executar em qual ambiente? (teste / produção / ambos) |
| `acao` `servico` `evento` `job` `regra` | Nome exibido correto? Entidade correta? Quais perfis têm acesso? (no addon, confirme o que o `menu.xml` já respondeu) |
| `jar` | Caminho de destino no servidor? (Enter = padrão Sankhya) |
| `dashboard` / `relatorio` | Nome exibido no Sankhya? Qual entrada em `funcionalidades` representa? |

Ao indicar a funcionalidade correspondente para `tela_adicional`, `dashboard` ou
`relatorio`, defina o `tipo_acesso` da entrada em `funcionalidades`.

Ao final: *"Há itens não detectados automaticamente? (parâmetros, scripts, telas)"*

### 3.5 Passos manuais e pontos do projeto

**Tipos do checklist.** A lista é fechada: `tela_adicional`, `parametro`, `script_sql`,
`acao`, `servico`, `evento`, `job`, `regra`, `jar`, `dashboard`, `relatorio`,
`passo_manual` e `outro` (com o campo `rotulo` com o nome do tipo). O gerador **recusa**
tipo fora da lista, com a lista de itens inválidos na mensagem.

**Passos manuais.** Muitos projetos mantêm em Markdown a lista viva de passos que o
deploy não faz sozinho (configuração de tela, permissão, preferência, filtro salvo). Se
existir `docs/deploy-passos-manuais.md` (ou o arquivo que o `CLAUDE.md` indicar), não
copie à mão:

```bash
python {SKILL_DIR}/scripts/importar_passos.py docs/deploy-passos-manuais.md --pontos docs/pontos-de-atencao.md
```

A tabela com a coluna `Passo` vira itens `passo_manual` (campos `nome`, `onde`,
`descricao`, `observacao`) e entra no checklist; "Quando" com "antes" ou "pré" vai para
`pre_requisitos`, o resto para `pos_deploy`. O script já tira o markdown e troca o
travessão por vírgula, para o lint da Etapa 6.5 não barrar.

**Pontos de atenção.** `pontos_entrega` traz as linhas cujo destino é a entrega. Muitas são
técnicas demais para o cliente: **resuma em linguagem funcional** em `observacoes` ou
`limitacoes_gerais`, e deixe de fora o que só interessa a quem desenvolve. Não inclua
achado de review nem detalhe de segurança.

---

## Etapa 4 — Leitura do escopo

Se o usuário informou documento de escopo:

```bash
python {SKILL_DIR}/scripts/ler_escopo.py "<caminho>" 6000
```

Suporta `.md`, `.txt`, `.docx` e `.pdf` (instala `python-docx`/`pdfplumber` se faltarem).
Use o texto para enriquecer `objetivo` e os `passos` — não para inventar funcionalidade
que não existe no código.

---

## Etapa 5 — Confirmação do objetivo

> "O objetivo abaixo foi gerado a partir da análise dos fontes. Edite se necessário e confirme:
>
> ---
> {objetivo}
> ---"

---

## Etapa 6 — Testes de homologação

Só se `INCLUIR_HOMOLOGACAO`. Preencha `testes` de cada funcionalidade com os templates
abaixo, substituindo apenas os placeholders pelos slots da Etapa 2. Não altere a
estrutura nem a ordem.

**`acao`** — 2 testes fixos + 1 condicional:

```
1. nome:     Executar '{titulo}' com {condicao_valida}
   esperado: Operação concluída. {resultado_principal}
2. nome:     Tentar executar '{titulo}' em condição inválida: {condicao_invalida}
   esperado: Sistema bloqueia com a mensagem: "{mensagem_bloqueio}"
3. nome:     Usuário sem perfil '{perfil}' tenta executar '{titulo}'
   esperado: Acesso negado ou botão indisponível para o perfil
```

**O teste 3 só existe quando `perfil` foi identificado no fonte.** Se `perfil` for
`"não identificado"`, omita-o. Um teste com perfil vazio não é verificável.

**`servico`** — 2 testes fixos + 1 condicional. A operação chega pela tela, então o
cenário se escreve do ponto de vista de quem opera:

```
1. nome:     Executar '{titulo}' pela tela com {condicao_valida}
   esperado: Operação concluída. {resultado_principal}
2. nome:     Executar '{titulo}' em condição inválida: {condicao_invalida}
   esperado: Sistema bloqueia com a mensagem: "{mensagem_bloqueio}"
3. nome:     Usuário sem a permissão '{perfil}' aciona '{titulo}'
   esperado: Acesso negado ou ação indisponível na tela
```

**O teste 3 só existe quando a permissão foi identificada** — nos addons ela costuma vir
do `<acesso>` no `menu.xml`, não do fonte Java. Não identificada, omita.

**`evento`** — 2 testes:

```
1. nome:     Realizar operação que dispara '{titulo}' com {condicao_valida}
   esperado: Evento processa sem erros. {resultado_principal}
2. nome:     Realizar operação bloqueada por '{titulo}': {condicao_invalida}
   esperado: Operação impedida com a mensagem: "{mensagem_bloqueio}"
```

**O teste 2 pressupõe que o evento bloqueia.** Se não houver `mensagem_bloqueio`
no fonte (listener que só propaga efeito, sem lançar exceção), troque-o pelo
caminho negativo real:

```
2. nome:     Realizar operação que NÃO deve disparar '{titulo}': {condicao_invalida}
   esperado: Nenhum efeito aplicado. {consequencia_da_nao_execucao}
```

**`job`** — 2 testes:

```
1. nome:     Acionar '{titulo}' com registros pendentes ({condicao_valida})
   esperado: Processamento correto. {resultado_principal}
2. nome:     Acionar '{titulo}' sem dados novos ou já processados
   esperado: Execução finaliza sem erros, sem duplicidade de processamento
```

**`regra`** — 2 testes:

```
1. nome:     Executar ciclo atendendo '{titulo}': {condicao_valida}
   esperado: Ciclo permitido sem bloqueio. {resultado_principal}
2. nome:     Executar ciclo violando '{titulo}': {condicao_invalida}
   esperado: Ciclo bloqueado com a mensagem: "{mensagem_bloqueio}"
```

`{resultado_principal}` e `{condicao_*}` entram como frase própria, começando com
maiúscula. Não emende com travessão — ver Etapa 6.5.

---

## Etapa 6.5 — Revisão de linguagem (obrigatória)

Todo o texto do documento vem da sua análise, não dos scripts. Sem esta etapa a
entrega sai com cara de texto gerado por IA e o cliente percebe.

Grave o `dados.json` e rode o lint **antes** de gerar:

```bash
python {SKILL_DIR}/scripts/revisar_texto.py <dados.json>
```

Ele varre `objetivo`, `limitacoes_gerais`, `titulo`, `passos`, `obs`,
`limitacoes`, os `testes`, as legendas das evidências e as descrições do checklist —
e trava (código 1) em:

| Regra | O que acusa |
|---|---|
| `travessao` | `—`, `–` ou ` -- ` na prosa |
| `gerundio` | oração de gerúndio pendurada no fim da frase ("…, garantindo a integridade.") |
| `inflado` | vocabulário de propaganda (robusto, eficiente, crucial, vale ressaltar…) |
| `copula` | fuga do verbo "ser" ("serve como", "atua como") |
| `negativa` | paralelismo negativo ("não apenas… mas…") |
| `negrito` | `**markdown**` dentro de campo de texto |

Campos de identificação (`caminho_sistema`, `classe`, `arquivo`, `entidade`) e
mensagens do sistema entre aspas ficam fora do lint — o travessão ali é legítimo.

**Corrija o `dados.json` e rode de novo até sair limpo.** Só então prossiga.

Lint limpo não encerra a revisão. Confira à mão o que regex não vê: regra de três
inventada (conferir a contagem contra o fonte), sinônimos alternados para o mesmo
conceito, passo sem sujeito e frase final que só repete a anterior.

Regras completas com exemplos: `references/linguagem.md`.

---

## Etapa 6.6 — Coleta de evidências

Só se `COLETAR_EVIDENCIAS`. As capturas entram no documento pelo `dados.json`, nos
dois formatos: no HTML como galeria dentro do caso de teste, no DOCX em **07 Anexos ›
Capturas de tela**, com legenda "Evidência NN — …".

### Onde capturar

Pergunte **antes** de abrir qualquer navegador, em uma única mensagem:

> 1. Qual a URL da base onde vou capturar?
> 2. É base de teste ou homologação? Confirme que **não** é produção.

**Não existe URL padrão e você não deduz nenhuma.** Cada colega roda contra o ambiente do
cliente dele. Se o projeto declarar a URL (`docker-compose.yml`, `.env`, `README.md`,
`docs/`), ofereça o que achou como sugestão a confirmar; não achou, pergunte e espere.
Base de produção: não capture, peça a de teste.

### Qual ferramenta

**Detecte antes de propor qualquer coisa** — a skill roda na máquina de outros colegas,
não nesta:

1. Você tem as tools `mcp__claude-in-chrome__*`? Use a aba já autenticada do usuário.
   Captura com `computer` / `action: "screenshot"` / `save_to_disk: true`.
2. Senão, `npx playwright --version` responde? Gere o harness com a engine do navegador
   dele (`chromium` · `firefox` · `webkit`). Se o projeto já tem harness em `tools/`,
   reuse-o.
3. Senão, mostre o comando de instalação e **pergunte** antes de instalar.
4. Recusou, ou nada disponível → modo manual: o usuário tira os prints, você monta o
   JSON e escreve as legendas.

A coleta é conveniência. O documento nunca depende dela — sem evidência o bloco de
homologação sai em branco, do jeito que sempre saiu.

Grave em `{PASTA_DEMANDA}/Documentacao/evidencias/` (ou na `pasta_evidencias` do
`metadados.json`), um arquivo por caso, nomeado `hom-fc{N}-{M}.png` (`N` = posição da
funcionalidade, `M` = posição do teste). Preencha `evidencias` e `status` de cada teste
no `dados.json` (no modo por fase, no `fases/<fase>.json`). Imagens organizadas de outro
jeito, como as de um registro por fase, valem do mesmo modo: o `arquivo` de cada
evidência é só o caminho relativo à pasta de evidências.

**Cenário negativo grava dado na base.** Confirme com o usuário antes de disparar
qualquer ação de escrita, e trabalhe em base de teste.

**Nunca escreva usuário e senha em script, em `dados.json` ou no repositório.** Com a
extensão, a sessão do navegador já está logada. Com o Playwright, abra em
`headless: false`, deixe o usuário logar na janela e salve a sessão com `storageState`
para as capturas seguintes.

Protocolo de captura, matriz de navegadores e detalhes de instalação:
`references/coleta-evidencias.md`.

Ao final, rode o lint da Etapa 6.5 de novo — as legendas também são texto de entrega.

---

## Etapa 7 — Geração

Grave o `dados.json` (contrato abaixo) e execute o script do formato escolhido:

```bash
python {SKILL_DIR}/scripts/gerar_html.py /caminho/dados.json
python {SKILL_DIR}/scripts/gerar_docx.py /caminho/dados.json
```

Os scripts validam o `dados.json` (tipos do checklist) e, se o arquivo de saída estiver
aberto em outro programa (o Word, por exemplo), **param com a mensagem** "Feche o
arquivo e rode de novo". Repasse o pedido ao usuário, espere a confirmação e rode de novo.

**Sumário do DOCX:** com Word instalado (Windows), o script abre o arquivo em segundo
plano, atualiza o sumário e salva (`"sumario_atualizado": true`, alguns segundos). Sem
Word, o arquivo sai marcado para atualizar os campos e o Word pergunta "Deseja atualizar
os campos?" na abertura. Nesse caso avise o usuário para responder **Sim**. Feche o
`.docx` antes de regerar: arquivo aberto no Word bloqueia o backup da versão anterior.

Grave o JSON fora da pasta de entrega (use o diretório de scratchpad da sessão) — ele é
insumo, não artefato de entrega.

O HTML sai com um botão **🖨️ Gerar PDF** na sidebar (chama a impressão nativa do
navegador, `window.print()`, reaproveitando o mesmo CSS que monta a capa e oculta a
sidebar). É o próprio usuário quem clica — normalmente depois de completar a
homologação (evidências e legendas) e exportar. Não gere o PDF por fora nem antecipe
esse clique; é o usuário quem decide o momento.

### Contrato `dados.json`

```jsonc
{
  "arquivo_saida": "<PASTA_RAIZ>/<PASTA_DEMANDA>/Documentacao/Entrega - <NOME>.html",
  "parceiro": "Cliente X",
  "id_demanda": "DEM-1234",            // "" se não houver
  "nome_customizacao": "Pesagem de Entrada",
  "caminho_sistema": "Menu › Beneficiamento › BEN — Pesagem de Entrada",
  "permissoes": "Balança, Supervisor de Recebimento",
  "responsavel_tecnico": "Dev A → Dev B (a partir da v1.1)",
  "email_responsavel": "dev.b@sankhya.com.br",
  "telefone_responsavel": "(34) 99999-0000",
  "solicitante_sankhya": "Ana Paula Souza (GP)",
  "solicitante_parceiro": "Roberto Mendes",
  "modulo_area": "Beneficiamento",
  "observacoes": "",                   // 03 Observações; "" sai como "—"
  "anexos_tecnicos": "",               // 03 Anexos técnicos; "" sai como "—"
  "objetivo": "...",                   // 03 Descrição da customização
  "changelog": ["Ajuste na tolerância de peso."],   // [] na primeira geração
  "limitacoes_gerais": ["..."],
  "rascunho": false,                   // true = documento por fase, sem versão (ver acima)
  "incluir_homologacao": true,
  "incluir_assinaturas": true,
  "assinaturas": ["Roberto Mendes — Líder do Projeto"],   // [] = 5 papéis do modelo
  "cidade": "Uberlândia",
  "homologacao": { "responsavel": "", "data": "", "resultado": "", "pendencias": "" },
                                       // resultado: aprovado | reprovado | ""
  "treinamento": { "data": "", "publico": "", "material": "", "contato": "" },
  "funcionalidades": [
    {
      "titulo": "Calcular Pesagem",
      "tipo": "acao",                  // acao | servico | evento | job | regra
      "icone": "⚖️",
      "passos": ["O usuário seleciona o ticket.", "O sistema calcula o peso líquido."],
      "obs": "Requer perfil Balança.",
      "dicas": ["Confira a tara antes de calcular."],
      "limitacoes": "Irreversível após o encerramento.",
      "tipo_acesso": "tela",           // relatorio | tela | dashboard | ""
      "classes": ["CalculoPesoController"],   // opcional: "Classes envolvidas" (por tela)
      "testes": [{
        "nome": "...",
        "esperado": "...",
        "status": "aprovado",          // pendente | aprovado | reprovado; default pendente
        "evidencias": [{ "arquivo": "hom-fc1-1.png", "legenda": "..." }]
      }]
    }
  ],
  "pasta_evidencias": "",              // default: <pasta do documento>/evidencias
  "checklist_deploy": {
    "pre_requisitos": [
      { "tipo": "tela_adicional", "nome": "AD_X", "arquivo": "Metadados_AD_X.zip", "observacao": "" },
      { "tipo": "parametro", "nome": "X_ALIQ", "descricao": "", "tipo_valor": "", "valor_padrao": "" },
      { "tipo": "script_sql", "nome": "create_ad_x.sql", "observacao": "" }
    ],
    "pos_deploy": [
      { "tipo": "acao", "nome_exibicao": "Calcular X", "entidade": "AD_X",
        "tipo_sankhya": "AcaoRotinaJava", "classe": "br.com...", "perfis": "" },
      { "tipo": "jar", "arquivo": "id2009x-1.0.0.jar", "caminho_servidor": "" },
      { "tipo": "dashboard", "arquivo": "id2009x.zip", "observacao": "" },
      { "tipo": "passo_manual", "nome": "Criar a aba", "onde": "Produtos > Configuração da Tela",
        "descricao": "Arrastar os campos KMBS_.", "observacao": "Origem: D7" },
      { "tipo": "outro", "rotulo": "Treinamento", "nome": "Treinar a equipe de compras" }
    ],
    "marcados": ["Calcular X"]         // itens já marcados (o importar_estado_html grava)
  }
}
```

Todos os campos são opcionais exceto `arquivo_saida`. `versao` **não** entra no JSON —
quem decide é o script.

`evidencias[].arquivo` é relativo a `pasta_evidencias`, ou absoluto. Sem `status`, um
teste com evidência sai como aprovado; sem evidência, pendente.

Arquivo declarado e ausente **não interrompe a geração**: o script avisa no stderr, lista
o caso em `evidencias_faltando` no JSON de saída e segue com as evidências que existem.
Falha de captura não é motivo para ficar sem documento — mas **repasse a lista ao usuário
na Etapa 8**, senão a entrega sai furada sem ninguém perceber.

### Versionamento

Automático. O script mantém `.historico-entregas.json` na pasta `Documentacao`:
primeira geração é `1.0`; se o arquivo já existe, sobe o minor, renomeia o anterior para
`Entrega - {NOME} v{anterior}.{ext}` e acrescenta o `changelog` ao histórico, que é
renderizado como tabela no documento. HTML e DOCX do mesmo módulo têm versões
independentes.

**Rascunho** (`"rascunho": true`) não entra nessa conta: não ganha número, não faz backup
e não grava histórico. A primeira geração sem rascunho depois dele é a `1.0`, e o rascunho
é recusado depois da primeira entrega. A versão marca o que foi **entregue ao cliente**,
não o que foi montado durante o desenvolvimento.

---

## Etapa 8 — Retorno ao usuário

Informe: arquivo gerado · versão (ou "rascunho") · backup da versão anterior (se houve) · lista numerada
das funcionalidades documentadas · total de testes por funcionalidade (se houve
homologação) · total de evidências embutidas (se houve coleta).

Se o script devolveu `evidencias_faltando`, liste caso a caso o que não entrou no
documento e pergunte se o usuário quer capturar de novo ou seguir assim.

Se `FORMATO = html` **e** `INCLUIR_HOMOLOGACAO`, exiba também — pulando os passos que a
coleta da Etapa 6.6 já cobriu. **No modo por fase, não exiba:** o usuário já conhece o
procedimento de exportar e substituir o arquivo, e o próximo passo importa o estado do HTML
sozinho.

> **Como usar o bloco de Homologação:**
>
> 1. Abra o `.html` no navegador e vá até **Homologação**.
> 2. Clique no status de cada teste (⏳ → ✅ → ❌) e use **📎 Adicionar evidência** para anexar a imagem de tela — pode anexar várias em sequência.
> 3. Preencha a legenda abaixo de cada imagem anexada, descrevendo o que ela mostra.
> 4. Clique em **↓ Exportar com evidências** — gera um novo HTML com as imagens e legendas embutidas em base64 e o checklist de deploy preservado.
> 5. **Substitua** o arquivo original pelo exportado para tornar as evidências permanentes.
> 6. Para corrigir: abra o exportado, remova/substitua a imagem ou legenda e exporte de novo.
> 7. Quando o documento estiver pronto pra assinatura, clique em **🖨️ Gerar PDF** — abre o diálogo de impressão do navegador; escolha "Salvar como PDF" como destino.

---

## Etapa 9 — Registro no README do projeto

Com o documento gerado, registrar no índice de documentação do README, **com OK do usuário** (mostrar o que
será gravado). O script é o da skill `sankhya-arquitetura` e fica na pasta irmã desta:

```bash
python {SKILL_DIR}/../sankhya-arquitetura/scripts/readme_indice.py atualizar <raiz-do-projeto>
```

- O bloco `sankhya-readme` lista a Entrega (e a Arquitetura, ou a pendência de rodar a skill dela) e grava o hash
  que o hook `gate-readme` e a skill `sankhya-commit` conferem. Rodar de novo atualiza, não duplica.
- README inexistente: propor o esqueleto mínimo (`--criar`, campos "pendente") e só criar com OK. Não criar README
  detalhado: o documento de entrega já tem esse conteúdo.
- **Modo por fase:** registrar só na finalização (o rascunho muda a cada fase). Sem `python`, avisar e seguir.
- O README alterado entra na lista do commit.

---

## Manutenção

Após mexer nos scripts, rode o auto-teste:

```bash
python {SKILL_DIR}/scripts/test_geracao.py
python {SKILL_DIR}/scripts/test_importadores.py
```

O primeiro gera HTML e DOCX de exemplo em diretório temporário e valida escape, paleta,
versionamento, backup, histórico, o preenchimento do modelo v.4 (capa, controle,
seções, assinaturas) e as evidências embutidas nos dois formatos. O segundo valida o
rascunho (sem versão, 1.0 na primeira entrega, recusado depois dela), os tipos do
checklist, a montagem da pasta do documento, o ciclo "continuar do HTML exportado" e os
importadores de passos, pontos e evidências.

**Modelo novo da DS:** troque `assets/modelo-entrega-v4.docx`. O `gerar_docx.py` acha os
pontos de preenchimento pelo texto dos rótulos e placeholders do modelo (ex.: tabela com
"Número da solicitação", parágrafo "< Cidade >"). Se a DS mudar esses textos, o script
falha com `LookupError` dizendo qual âncora sumiu: ajuste a âncora e rode o auto-teste.
Os fundos `capa-fundo.jpg` e `contracapa-fundo.jpg` do HTML saem do mesmo modelo
(`word/media/`).

## Referências

| Tópico | Arquivo |
|---|---|
| Categorias de artefatos, extração por tipo de classe, indicadores de permissão | `references/analise-fontes.md` |
| Linguagem funcional e marcas de texto gerado por IA | `references/linguagem.md` |
| Paleta, tipografia, regra HTML × DOCX, template | `references/design-system.md` |
| Coleta de evidências: ferramentas, navegadores e protocolo | `references/coleta-evidencias.md` |
| Cores, tipografia, logo e metadados de tipo (implementação) | `scripts/_brand.py` |
