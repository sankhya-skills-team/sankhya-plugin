---
name: sankhya-rdm
description: Esta skill deve ser utilizada quando o usuário pedir para "gerar RDM", "criar requisição de mudança", "montar RDM de deploy", "RDM de add-on", "RDM de módulo Java", "RDM de script de banco", "plano de trabalho e retorno do deploy", "janela de mudança", ou quiser revisar/validar os horários de uma RDM já preenchida (JSON salvo pela página da RDM). Conduz uma entrevista guiada, calcula os planos de trabalho, retorno e validação por script e entrega o JSON e o HTML da RDM, com PDF no padrão do documento de entrega (capa e contracapa da sankhya-doc-entrega).
---

# RDM — Requisição de Mudança por entrevista guiada

Gera a RDM de uma mudança em produção Sankhya: deploy de **add-on**, de **módulo Java** (JAR) ou de **script de banco** avulso. O modelo conduz a entrevista; os horários, totais e a indisponibilidade saem **só do script** `montar_rdm.py`. Horário calculado de cabeça desalinha (duração trocada entre linhas, total que não soma), e é exatamente isso que a RDM não pode ter.

## Fluxo

1. **Detectar antes de perguntar.** Na pasta do projeto, levante o que der e ofereça como resposta pronta:
   - Tipo: `datadictionary/` ou `dbscripts/` na raiz → `addon`; `AcaoRotinaJava`/`EventoProgramavelJava` sem essas pastas → `modulo`; só `.sql` → `script`.
   - Componente e versão: nome do projeto e versão em `build.gradle`, `pom.xml` ou última tag git.
   - Cliente: nome da pasta do cliente. Responsável pelo deploy: `git config user.name`.
2. **Entrevistar em blocos**, um bloco por mensagem (ou uma chamada de pergunta com opções), sempre mostrando o que já foi detectado para a pessoa só confirmar. Não pergunte o que já está respondido.

   | Bloco | Perguntas | Campos da entrevista |
   |---|---|---|
   | 1. Identificação | tipo de mudança, componente, versão nova e atual, cliente, solicitante, tipo de RDM (básica, emergencial, modelo, retificadora), objetivo | `tipo`, `componente`, `versao_nova`, `versao_atual`, `cliente`, `solicitante`, `tipo_rdm`, `objetivo` |
   | 2. Janela | data e hora de início; para a aplicação? a publicação exige a aplicação **no ar**? tem script de banco? a versão atual volta republicando o pacote dela ou por outro procedimento? | `data`, `hora`, `para_aplicacao`, `publicar_com_aplicacao_no_ar`, `script_banco`, `retorno_versao_atual` |
   | 3. Passos extras | tarefas além do padrão (ex.: importar configuração de usuários), com duração, responsável e **como reverter** | `passos_extras[]` |
   | 4. Pessoas | quem faz o deploy, quem para/inicia a aplicação, quem cuida do banco, quem valida; acionamentos com atuação, telefone e e-mail | `responsaveis`, `contatos[]` |
   | 5. Impacto | afeta monitoração (o quê)? coincide com o backup? afeta documentação (quais)? outros sistemas, impacto da não execução, observações, documentação a atualizar | `monitoracao`, `coincide_backup`, `documentacao`, `outros`, `impacto`, `observacoes`, `docs[]` |

   "Afeta documentação" trata de documentos de **infraestrutura** mantidos pela operação do cliente; em deploy de add-on, módulo ou script a resposta quase sempre é não. Se for sim, os itens de `documentacao.itens` são: `dados_gerais` (ficha do ambiente: servidores, IPs, versões, acessos), `mapa_rede` (diagrama de rede, firewalls, portas), `mapa_san` (armazenamento em rede: volumes e discos), `doc_sh` (scripts shell `.sh` de operação do servidor), `politica_backup` (o que entra no backup, frequência, retenção), `monitoracao` (serviços monitorados e alertas), `inventario` (lista de servidores) e `outros`.

   Mostre as durações padrão (tabela abaixo) e pergunte só se alguma muda. Passo extra sem reversão: pergunte uma vez se precisa de reversão; se não, siga.
3. **Gravar `entrevista.json` no scratchpad** da sessão (é insumo, não artefato). Em `saida`, a pasta da RDM no projeto. Contrato em `examples/entrevista-exemplo.json`.
4. **Montar:**
   ```bash
   python {SKILL_DIR}/scripts/montar_rdm.py <scratchpad>/entrevista.json
   ```
   Grava `RDM_<componente>_<versão>.json` e `.html` em `saida` e imprime a validação.
5. **Tratar a validação.** `erros` não deveriam aparecer numa RDM recém-montada; se aparecerem, corrija a entrevista e rode de novo. `avisos` viram uma pergunta à pessoa (ex.: passo sem reversão); a resposta entra na entrevista e o script roda de novo.
6. **Entregar** os dois caminhos e a tabela do plano de trabalho. O PDF é a pessoa quem gera, pelo botão **🖨️ Gerar PDF** da página (destino "Salvar como PDF", sem "Cabeçalhos e rodapés"). Não gere o PDF por fora.

## Revisar uma RDM já preenchida

Quando a pessoa trouxer o JSON salvo pela página (às vezes editado pelo cliente):

```bash
python {SKILL_DIR}/scripts/validar_rdm.py <rdm.json>
```

Confere: encadeamento das tarefas (buraco ou sobreposição), retorno começando no fim do trabalho, duração sem e com fallback, indisponibilidade (da parada até a liberação), janela da validação dentro do trabalho, mesmo passo com a mesma duração nos dois planos, ordem iniciar/publicar igual nos dois planos e passo próprio sem reversão. Relate erros e avisos com o valor certo ao lado. **Só altere o JSON com OK da pessoa**; para refazer horários, prefira refazer a entrevista e rodar o `montar_rdm.py`, em vez de editar horas à mão.

## Durações padrão (minutos)

| Chave em `duracoes` | Passo | Min |
|---|---|---|
| `backup` | Gerar backup | 10 |
| `parar` | Parar a aplicação | 5 |
| `iniciar` | Iniciar a aplicação | 10 |
| `publicar` | Publicar / republicar (add-on ou JAR) | 10 |
| `banco` | Executar scripts de banco | 15 |
| `rollback_banco` | Rollback de banco no retorno | 15 |
| `conferir` | Conferir versão e logs | 10 |
| `validar` | Validar e liberar aos usuários | 15 |
| `validar_retorno` | Validar após o retorno | 10 |

## Regras de montagem

- **Ordem:** backup → parar → scripts de banco → publicar e iniciar → passos extras → conferir → validar. Com `publicar_com_aplicacao_no_ar`, a aplicação sobe **antes** de publicar, no trabalho **e** no retorno.
- **Retorno:** parar → rollback de banco → republicar a versão atual e iniciar (mesma ordem do trabalho) → reversões dos passos extras (`Reverter: <tarefa> — <como>`) → validar.
- **Versão atual que não volta por pacote** (tela legada em outra tecnologia, recurso desligado por parâmetro, componente de outro fornecedor): preencha `retorno_versao_atual` com `{"tarefa": "<como volta>", "minutos": N, "responsavel": "..."}`. A tarefa entra no lugar do "Republicar" e o backup deixa de falar em pacote. Pergunte sempre que a versão atual não parecer uma versão do mesmo componente (ex.: nome de tecnologia em vez de número).
- **Indisponibilidade:** do início de "Parar a aplicação" ao fim do plano de trabalho (liberação). Sem parada, `00:00`.
- **Validação da mudança:** do início ao fim do plano de trabalho; não inclui o retorno, que só acontece se a validação falhar.
- Janela que passa da meia-noite não é suportada: o script recusa e pede outro horário.

## Visual e arquivos

- O HTML vem de `assets/rdm.html`, com os dados embutidos. A página edita, salva no navegador (por arquivo), exporta/importa JSON e imprime.
- Capa, contracapa e logo vêm de `../sankhya-doc-entrega` (`scripts/_brand.py` e `assets/*.jpg`), a fonte única do visual. Sem essa skill o script para com erro explícito.
- Tela em cores claras Sankhya; impressão no padrão do documento de entrega (títulos numerados, tabelas com cabeçalho navy, caixas de nota).

## Skills relacionadas

- `sankhya-doc-entrega`: documento de entrega do desenvolvimento; fornece o visual da impressão.
- `sankhya-conduzir-desenvolvimento`: na fase de Entrega, a RDM é o passo seguinte quando o cliente exige janela de mudança.
