# sankhya-rdm

Skill para Claude Code que gera a **RDM (Requisição de Mudança)** de um deploy Sankhya por entrevista guiada: add-on, módulo Java ou script de banco avulso.

## O que esta skill faz

- Detecta tipo, componente, versão e responsável no projeto e conduz a entrevista em 5 blocos
- Calcula por script os planos de trabalho, retorno e validação, os totais e a indisponibilidade
- Gera o JSON e o HTML da RDM; o PDF sai pelo botão "Gerar PDF" da página, no padrão do documento de entrega
- Valida uma RDM já preenchida (inclusive editada pelo cliente) e aponta horários incoerentes

## Quando acionar

> gerar RDM · criar requisição de mudança · RDM de deploy · RDM de add-on · RDM de módulo Java · RDM de script de banco · plano de trabalho e retorno · revisar horários da RDM

## Estrutura da skill

```
sankhya-rdm/
├── SKILL.md                     Roteiro da entrevista e regras (carregado pelo Claude Code)
├── README.md                    Este arquivo
├── assets/
│   └── rdm.html                 Página da RDM (tela clara Sankhya, impressão no padrão de entrega)
├── examples/
│   └── entrevista-exemplo.json  Contrato da entrevista (caso real de deploy de add-on)
└── scripts/
    ├── montar_rdm.py            Entrevista → JSON + HTML da RDM, com validação
    ├── validar_rdm.py           Confere horários e totais de uma RDM
    └── test_rdm.py              Testes (python test_rdm.py)
```

## Dependências

- Python 3.9+, sem bibliotecas externas
- Skill `sankhya-doc-entrega` no mesmo plugin (capa, contracapa e logo da impressão)

## Skills relacionadas

- `sankhya-doc-entrega`: documento de entrega do desenvolvimento
- `sankhya-conduzir-desenvolvimento`: condução da demanda até a entrega
