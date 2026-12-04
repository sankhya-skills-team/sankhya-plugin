# sankhya-arquitetura

Gera o **mapa explorável da arquitetura de um Addon Studio ou de um Módulo Java** em um HTML único e offline, na
identidade do documento de entrega (navy e verde, barra lateral, tema escuro ou claro).
Piloto, uma rotina por arquivo. O documento de Módulo Java se chama "Arquitetura da customização". Saída em `docs/arquitetura/` do projeto (Addon), com o
`processo.<rotina>.json` ao lado; em Módulo Java, a subpasta `arquitetura` da documentação da demanda.
O Módulo Java foi validado só em um projeto simples e pode precisar de ajuste (ver `references/modulo-java.md`).

## O que faz

- **Fato do código** (script): tabelas e relações do `datadictionary/`, telas e cadastros do
  `menu.xml`, telas HTML5, serviços (`@Controller`), listeners, jobs, botões de ação, objetos de banco
  de `dbscripts/` (índice, view, carga, procedure), arquivos `.sql` de `resources/` que o Java carrega, constantes e mensagens de bloqueio.
- **Processo de negócio** (escrito e revisado por pessoa): passos em visão de usuário/consultor,
  ancorados no que o código tem. Âncora inexistente derruba a geração.
- **Rastreio por método**: o que cada passo realmente usa (tabelas, classes, mensagens) vem
  de seguir as chamadas a partir do método do serviço, não de listar toda classe citada.
- **Uma rotina por documento**: o HTML traz só o que a rotina alcança (tela, serviços, tabelas, classes e regras), com tabela e classe de outro pacote marcadas como compartilhadas. Falta algo? `escopo.incluir` no `processo.json` e a skill deriva o resto a partir da tela citada.
- **Tour embutido**: botão no topo com um passo a passo de como usar o documento (destaca o
  elemento, diz onde clicar e segue para a seção seguinte). Só ensina a usar; o roteiro está em
  `ETAPAS_DO_TOUR`, no template.
- **Exploração**: clique no passo abre painel com serviço, classes, tabelas e regras, e os
  chips de camada (front, backend, banco) em cada cartão; busca inversa "onde é usado?".

## Quando acionar

"arquitetura do addon", "mapa do processo", "diagrama de tabelas", "documentar a arquitetura de
uma rotina", "visão técnica do addon", "arquitetura do módulo".

## Estrutura

```
sankhya-arquitetura/
├── SKILL.md                 instruções e fluxo
├── README.md                este arquivo
├── references/processo.md   esquema do processo.json, âncoras, limites do código, como escrever
├── references/modulo-java.md  como a skill lê um Módulo Java, o que cobre e o que não cobre
├── assets/visualizador.html template único (CSS + JS), dois temas
├── assets/logo-dstech.svg   logo DSTech compacto (barra lateral, abaixo do Sankhya)
└── scripts/
    ├── extrair.py           código -> mapa.json
    ├── fluxo.py             corpo e chamadas por método (rastreio)
    ├── rascunho.py          tela ou cadastro -> processo.json de partida
    ├── registrar_readme.py  registra o documento no README do projeto (com OK do usuário)
    ├── readme_indice.py     índice de documentação do README e verificação "em dia" (hash); usado pelo hook gate-readme e pelo sankhya-commit
    ├── afetadas.py          quais arquivos de uma lista pertencem à rotina (aviso de processo defasado)
    ├── gerar_html.py        mapa.json + processo.json -> HTML (e avisos)
    ├── _brand.py            cores, fonte e logo Sankhya (de sankhya-doc-entrega); carrega o DSTech
    ├── modulo_java.py       leitura de Módulo Java (metadata.xml, interfaces, Objetos de Banco)
    ├── leitura.py           leitura de arquivos e de SQL, comum aos dois tipos
    ├── smoke_navegador.py   percorre o HTML gerado em Chrome ou Edge sem janela
    └── test_arquitetura.py  auto-teste com Addon e Módulo Java sintéticos
```

## Uso manual

```
python scripts/extrair.py <raiz-do-addon> mapa.json
python scripts/rascunho.py mapa.json tela:<Nome> processo.json     # opcional: ponto de partida
python scripts/gerar_html.py mapa.json processo.json arquitetura-<rotina>.html
python scripts/gerar_html.py mapa.json processo.json saida.html --tolerante   # só com ciência do usuário: âncora ausente vira aviso
python scripts/afetadas.py mapa.json processo.json <arquivos...>   # a rotina foi tocada?
python scripts/registrar_readme.py README.md processo.json arquitetura-<rotina>.html   # só com OK do usuário
python scripts/test_arquitetura.py
```

## Limites conhecidos

- Análise textual: reflexão e interface sem implementação no projeto não aparecem no rastreio.
- Tabela nativa ou `AD_` é achada por nome em texto e fica marcada "provável".
- Botão de ação que existe só no banco (procedure) não aparece; com classe Java, o texto vem do
  `@ActionButton` ou do Javadoc.
- Addon: testado em um projeto real (duas rotinas) e em projeto sintético.
- Módulo Java: testado em um projeto real simples (uma demanda, duas rotinas) e em projeto sintético. Pode haver
  situação não coberta (ver `references/modulo-java.md`); comunicar para ajustarmos.

## Dependências Python

Só biblioteca padrão (Python 3.8+). Nenhum pacote para instalar.

## Manutenção

`_brand.py` segue `sankhya-doc-entrega/scripts/_brand.py` nas cores e na fonte: ao mudar a
identidade visual lá, repetir aqui. A barra lateral tem dois logos: o Sankhya (inline em `_brand.py`, como no documento de
entrega) e, logo abaixo e menor, o DSTech compacto, em `assets/logo-dstech.svg` (variante cor
para fundo escuro, porque a barra é escura nos dois temas). Para trocar o DSTech, substituir o
arquivo; `_brand.py` o lê e o tamanho vem do CSS (`.logo-dstech`). Mudou o extrator: rodar `test_arquitetura.py` e subir `VERSAO_EXTRATOR`.
