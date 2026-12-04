# processo.json

Escrito por pessoa (ou por você, revisado). Modelo de referência: um processo de 8 a 12 passos.

```json
{
  "titulo": "Importação do Model Code",
  "descricao": "Uma frase: do que entra ao que sai.",
  "revisadoPor": "rascunho, ainda sem revisão",
  "fases": [{"label": "Análise"}, {"label": "Gravação"}],
  "raias": [{"id": "usuario", "label": "Usuário"}, {"id": "sistema", "label": "Sistema"}, {"id": "dados", "label": "Resultado"}],
  "nos": [
    {"id": "p1", "raia": "usuario", "coluna": 0, "titulo": "Anexa a planilha",
     "detalhe": "linha curta sob o título", "descricao": "Texto do painel, linguagem de negócio.",
     "regras": ["Regra em uma frase"], "ancoras": ["tela:MinhaTela"]}
  ],
  "ligacoes": [{"de": "p1", "para": "p2", "rotulo": "opcional", "tracejada": false}],
  "cartoes": [{"titulo": "Antes de gravar", "itens": ["Regra 1", "Regra 2"]}]
}
```

`raias`, `fases`, `cartoes`, `regras`, `revisadoPor` são opcionais. `raia` padrão: `usuario`, `sistema`, `dados`. `coluna`: posição horizontal (inteiro crescente). Dois passos podem dividir a coluna em raias diferentes.

## Âncoras

| Âncora | Resolve para |
|---|---|
| `tela:Nome` | pasta da tela HTML5 (`vc/.../html5/Nome`) |
| `cadastro:ID` | `<dynamicForm id>` do `menu.xml` |
| `servico:NomeSP` | `@Controller(serviceName)` |
| `servico:NomeSP#metodo` | idem, validando que o método público existe |
| `botao:Nome` | classe com `@ActionButton` (apelido de `classe:`; erro se a classe não for botão) |
| `objeto:NOME` | objeto de banco de `dbscripts/*.xml` (`nomeObjeto`): índice, view, carga, procedure, trigger |
| `objeto:sql/arquivo.sql` | arquivo `.sql` de `resources/` (caminho a partir de `resources/`) que o código carrega |
| `classe:Nome` | classe por nome simples (erro se houver duas); ou `classe:pacote.Nome` |
| `tabela:Nome` | tabela/view pelo nome ou por qualquer instância dela; tabela nativa (TGF*, AD_*) ou externa citada no dicionário também resolve |
| `campo:ENTIDADE.CAMPO` | campo adicional de tabela nativa (`campo:TGFPAR.AD_SITUACAO`); sem entidade identificada, `campo:AD_OBSERVACAO` |
| `dashboard:Nome` | dashboard pelo nome mostrado no documento (título do `.xml`, `<title>` do `.jsp`; nome repetido ganha o arquivo entre parênteses) |
| `relatorio:nome` | relatório `.jrxml` pelo `name` do `<jasperReport>` |

Campo adicional, dashboard e relatório entram no documento sem âncora quando a rotina usa o campo no código, ou quando o dashboard ou relatório lê tabela própria dela. Para trazer outros, `"escopo": {"incluir": ["dashboard:Nome"]}`.

Âncora inexistente ou ambígua faz `gerar_html.py` sair com erro listando todas.

## Limites vindos do código

Em qualquer texto do processo (cartões, descrição, regras, detalhe), `{{Classe.CONSTANTE}}` vira o valor da constante `static final int/long` da classe, lido do código. Com `|mb` o valor em bytes vira megabytes.

```json
"Arquivo acima de {{ModelCodeController.TAMANHO_MAXIMO_BASE64|mb}} é recusado"   →  "Arquivo acima de 4 MB é recusado"
"Grade acima de {{ModelCodeController.MAXIMO_LINHAS}} linhas é recusada"        →  "Grade acima de 500 linhas é recusada"
```

Só entram constantes literais (`500`, `4 * 1024 * 1024`). Classe ou constante inexistente derruba a geração, como uma âncora. Nunca digitar o número à mão: ele envelhece quando o código muda. O que não é número (extensões aceitas, formato esperado) é texto seu, lido do Javadoc ou do código do validador.

## Escopo da rotina

O documento traz só o que os passos alcançam (tela, serviço, tabelas, classes, regras). Tabela e classe de outro pacote que a rotina usa aparecem marcadas como compartilhadas. Para acrescentar algo que faltou, sem criar passo:

```json
"escopo": {"incluir": ["tela:OutraTela", "tabela:KMBS_OUTRA", "objeto:KMBS_TGFPRO_I02"]}
```

Objeto de banco da rotina entra sozinho quando o código a chama ou quando é de uma tabela própria dela; índice sobre tabela nativa (como `TGFPRO`) só entra se citado aqui. Citar uma tela ou cadastro traz os serviços que ela chama e o que eles tocam; citar serviço (com ou sem `#método`) ou classe traz o rastreio dela. Âncora inexistente derruba a geração. `"escopo": {"completo": true}` embute o addon inteiro. O pacote da rotina é o mais citado entre as classes ancoradas nos passos.

## Rascunho e avisos

`rascunho.py` gera um processo de partida a partir de uma tela (ou cadastro): um passo do usuário, um do sistema e um de resultado por chamada de serviço, com âncoras prontas. A `descricao` sai começando por "A escrever". O gerador imprime `aviso:` para cada passo ainda em rascunho e para tabela com cadastro próprio no menu, gravada num passo de resultado, cuja descrição não aparece no título nem na descrição do processo (o consultor lê o título e espera ver as entidades que a rotina cria). Staging, lote e tabela de apoio, que não têm cadastro, não geram aviso. Aviso não impede a geração.

## O que o gerador deriva (não escrever)

- `camadas` do passo (os chips do cartão): tela/cadastro = front, serviço/classe = backend, tabela/objeto de banco = banco, mais a camada da raia.
- `alcance`: classes, tabelas e serviços que o passo toca, rastreados por método (alimenta a busca inversa).
- `depende` ("Também usa"): classes que fazem algo nos métodos rastreados e que o passo não citou.
- `mensagens`: textos de exceção dos métodos rastreados.
- `objetos`: objetos de banco (dbscripts) que o passo chama, rastreados pelo nome em texto nos métodos do passo; aparecem no bloco "Objetos de banco" do painel.
- `transversal`: classes que a maioria dos passos usa (a partir de 3 passos e metade deles); saem de `depende`.

Para o rastreio ficar certo, ancore no **método** do serviço (`servico:NomeSP#metodo`) quando o passo é uma chamada só; citar a classe inteira soma todos os métodos dela.

## Como escrever bem

- Título do processo: citar todas as entidades principais que ele cria (ex.: se grava Model Code e Head Product No., os dois aparecem). O nome do pacote ou da tela costuma citar só uma. Quem decide o nome é a pessoa que revisa.
- Cartão de proteção ("o que fica protegido"): ler `beforeUpdate` e `beforeDelete` de cada `@Listener` das tabelas do processo. Separar o que é **chave** (PK no dicionário: nunca muda) do que é **campo com condição** (ex.: só não muda enquanto houver filho ligado), e citar também as exclusões bloqueadas. Não resumir tudo em "não pode ser alterado".
- Passo com vários campos (grade, formulário): descrever **cada campo** separadamente. Para cada um, dizer de onde vêm as opções (lista do cadastro, busca ao digitar, texto livre) e a regra que o valida (ex.: só ativos, só vigentes). Ler o JS da tela e o método do serviço que alimenta o campo; a primeira frase do Javadoc de cada método aparece no painel do passo e ajuda. Não estender a regra de um campo aos demais (o NCM tem busca ao digitar, o grupo não).
- Título: verbo + objeto, até 4 palavras. `detalhe`: até ~35 caracteres.
- Descrição: o que a pessoa vê/decide e o que o sistema garante. Sem nome de classe.
- Um passo por decisão ou gravação visível, não por método.
- Passo de dados (`raia: dados`) ancora nas tabelas gravadas; passo de sistema, no serviço.
