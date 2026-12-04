# Módulo Java: como a skill lê e o que cobre

A skill gera o mapa de um **Módulo Java Sankhya** (JAR importado à mão, sem Addon Studio) além do Addon. Foi validada em
**um projeto real simples** (uma demanda, duas rotinas) e em um projeto sintético. Outros projetos podem trazer situações
não previstas: avisar o usuário e pedir que informe o que não bater. A estrutura vem da skill `sankhya-modulo-java`.

## Como reconhece o tipo do projeto

| Sinal | Tipo |
|---|---|
| `datadictionary/` ou `dbscripts/` na raiz | Addon Studio |
| `Telas Adicionais/` na raiz, ou classe que implementa `AcaoRotinaJava`, `EventoProgramavelJava`, `RegraNegocioJava`, `Regra` ou `ScheduledAction` | Módulo Java |
| nenhum dos dois | desconhecido: `extrair.py` sai com código 3 e a skill pergunta ao usuário |

`meta.tipoDeProjeto` do mapa guarda o resultado, e o documento troca "do addon" por "do módulo" nos rótulos.

## Estrutura de um Módulo Java (como apareceu no projeto real)

A raiz do projeto é a **pasta da demanda**:

```
<demanda>/
├── Java/src/br/com/sankhya/<empresa>/<demanda>/{actionbutton,component,dto,enums,event,exception,repository,service}
├── Java/resources/sql/            .sql carregados pelo código (lido como "SQL em resources"; vale também uma pasta `resources` dentro do pacote)
├── Telas Adicionais/Metadados_<TABELA>.zip    metadata.xml do Construtor de Telas (e o JAR da entrega, que não é lido)
├── Objetos de Banco/              scripts de procedure, function, trigger, view...
├── Documentacao/                  documentos de entrega; a arquitetura vai em Documentacao/arquitetura/
└── Dashboards/, Javascript/, Relatorios/   não lidos
```

Arquivos `.saveFolder`, `README.md` de pasta e o JAR dentro do zip são ignorados.

## O que cada conceito do mapa vira

| No mapa | No Módulo Java | De onde vem |
|---|---|---|
| Tabela | Instância do Construtor de Telas | `metadata.xml`: `instanceDescription`, `tableInfo` (chave, descrição), `fields` (tipo, tamanho, obrigatório, aba, grupo, somente leitura), `relationShip` |
| Tabela nativa ou externa | Entidade citada numa relação ou no código | `relation/targetInfo@tableName` liga `Produto` a `TGFPRO` |
| Cadastro (tela) | Um por instância; `category` é a pasta do menu; `telaDescription` aparece no painel | `metadata.xml` |
| Botão de ação | Classe que implementa `AcaoRotinaJava` | texto do botão: `actions/action/description` (o cadastrado), senão `Descricao sugerida:` do Javadoc, senão a primeira frase dele; classe e entidade em `javaCall` |
| Evento (listener) | Classe que implementa `EventoProgramavelJava` | `events/event` (classe, entidade, nome cadastrado); os métodos `before*` e `after*` com corpo são mostrados no rótulo |
| Job e regra | `ScheduledAction`, `RegraNegocioJava` e `Regra` | pela interface; **sem exemplo real**, só no teste sintético |
| Objeto de banco | `.sql` de `Objetos de Banco/` e `.sql` de `resources/` com `CREATE` | `CREATE ... PROCEDURE/FUNCTION/TRIGGER/VIEW/TABLE/INDEX`; as tabelas vêm das palavras do SQL. O `.sql` de resources fica em "SQL em resources" com "cria <nome>" e é chamado pelo caminho ou pelo nome do objeto criado |
| Onde está configurado | Bloco "Configuracao no Sankhya" do Javadoc da classe | `Entidade:` (com `(tela TGFITE)` quando houver), `Tipo:`, `Descricao sugerida:` e os parâmetros do botão (`DTDE -- "De qual data?"`); aparece no painel da classe e no cartão |
| Entidade citada no código | `AdicionalEntityNames` | constantes `static final String` (e o Javadoc da constante: "Instancia de TGFDTP", "tabela AD_X") |

O botão fica ligado ao cadastro da entidade (`aciona`) e à tabela (`observa`). Entidade nativa citada no Javadoc da classe,
como `Entidade: ItemNota (tela TGFITE)`, vira a tabela `TGFITE`.

## O que vale igual ao Addon

Rastreio por método, constantes e limites, mensagens de bloqueio, `.sql` de `Java/resources`, escopo por rotina,
`escopo.incluir`, rascunho (`rascunho.py cadastro:<INSTANCIA>` monta um passo por botão), avisos, `--tolerante`,
`afetadas.py`, tour e o visualizador. Âncora de botão: `botao:NomeDaClasse`.

## Campos adicionais, dashboards e relatórios

- **Tabela × campo adicional.** No Módulo Java a tabela adicional leva `AD_` no nome (`AD_MODULO`, campos sem prefixo) e o campo adicional
  de tabela nativa leva `AD_` no nome do campo (`TGFPAR.AD_SITUACAO`, tabela sem prefixo). Instância com `isUpdate="true"` sobre
  tabela sem `AD_` é entidade **nativa** (tipo `nativa` no mapa) e cada campo `AD_` dela vira o nó `campo:ENTIDADE.CAMPO`.
- **`AD_X` citado no código** é tabela só se o projeto a define (metadados ou `CREATE TABLE`). Senão vira `campo:AD_X`, marcado
  "provável", sem entidade.
- **Dashboards** (`Dashboards/html5/<dash>/`): `model_XML_Oracle.xml` liga ao `.jsp`; o nome vem do `<title>` do `.jsp` (senão, o
  nome do arquivo). O `.zip` é o pacote que sobe ao Sankhya: igual ao `.jsp` avulso conta um dashboard só; só o zip lê o `.jsp`
  de dentro, em memória; zip diferente do avulso gera aviso no painel. Pastas `*_old` e `.claude` são ignoradas.
- **Relatórios** (`Relatorios/**/*.jrxml`): nome do `<jasperReport>`, pasta e as tabelas do `<queryString>`.
- As tabelas de dashboard e relatório vêm de `FROM` e `JOIN` na consulta e só contam se forem tabela do projeto ou nativa.

## O que a skill não lê (limites conhecidos)

- **Parâmetro do sistema** lido por `MGECoreParameter.getParameter(...)` não vira tabela, mesmo com nome `AD_...`.
- **Campo adicional criado só por script SQL** (`ALTER TABLE ... ADD AD_X`) não é lido: o campo só aparece se estiver no `metadata.xml` ou citado no código.
- **Agendamento do job** não está no código: o mapa mostra só a classe.
- **Controller** com `ServiceProvider` registrado à mão: não reconhecido (sem exemplo).
- **Evento sem registro no `metadata.xml`**: a entidade vem só do bloco "Configuração no Sankhya" do Javadoc.
- `Javascript/` e o conteúdo (JavaScript) dos dashboards: ignorados. Dashboards e relatórios entram só como inventário (ver abaixo).
- O texto do botão cadastrado e o nome do evento vêm como estão no Sankhya (o evento costuma estar em maiúsculas).
- Mais de um Módulo Java no mesmo repositório: o extrator lê tudo como um projeto só.
