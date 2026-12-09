# Guanapack PCP (Streamlit)

Ferramenta do PCP da Guanapack para **acompanhar os pedidos** (pedidos do dia, OTD, lead time de estoque e média
de venda, como na planilha **Analise_pedidos**) e **montar a programação das extrusoras**: **simulação da
programação** (cenários de fila, ajuste à mão, travas e comparação) e **encaixe em máquinas** dos pedidos sem estoque.
As regras vêm das planilhas **Analise_pedidos (rev011)** e **Analise-pcp-excel**. Este app substitui o antigo
Guanapack-Flask (arquivado em `Guanapack/#Antigos`), com todas as funções dele.

- Os **relatórios do ERP são lidos direto da pasta** (`.xls`), a cada consulta. Nada é importado.
- O **banco SQLite** (`dados/guanapack.sqlite3`) guarda só o que é do usuário: cadastros, locais da pasta
  por usuário e PC, parâmetros, módulos ativos, cenários salvos e auditoria.

## Como abrir

Dê dois cliques em **`iniciar.bat`**. Na primeira vez ele cria o ambiente (`.venv`) e instala as
dependências. Depois abre `http://localhost:8501`.

Pelo terminal:

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run app.py
```

Testes das regras: `.venv\Scripts\python.exe -m pytest -q`

## Relatórios usados

Salve os relatórios do ERP na pasta configurada (nomes padrão, que podem ser trocados em
Configuração > Arquivos):

| Relatório | Arquivo padrão | Usado em |
|---|---|---|
| Estoque de pallets | `ESTOQUE_PALLETS.xls` | Reserva (quem fica sem estoque), Pedidos do dia (seção 4) |
| Controle de pedidos (CTLR) | `CTLR_PEDIDOS.xls` | Pedidos do dia, OTD e lead time, Média de venda, data OTD (prazo) |
| Carteira de pedidos (PCP OF) | `PCP_OF_CARTEIRA_PEDIDO.xls` | Reserva, Encaixe |
| Solicitações de reserva | `SOLICITACOES_RESERVA.xls` | CTLR, Reserva |
| Planejamento das máquinas | `PCP_PLANEJAMENTO_GERAL.xls` | Fila atual das máquinas, status do pedido pela OF, atraso OTD |

Cada relatório é conferido antes do uso: **OK** · **Aviso** (salvo antes de hoje) · **Erro** (falta, não abre ou não é o
relatório certo (o app avisa quando o conteúdo parece ser de outro relatório)). A situação aparece na
Início e na barra lateral.

## Módulos

| Módulo | O que mostra |
|---|---|
| **Início** | Situação dos relatórios e atalhos |
| **Pedidos do dia** | A aba din_hoje: 1. **pedir nova data** (entrou desde o último dia útil e vai atrasar: pedir a troca em até 24 h; marque "Já pedi" e o pedido sai da lista), 2. **lead time de estoque** que entrou desde o último dia útil, com o que a reserva achou de estoque, 3. **vai atrasar** (OF com fim previsto depois da data OTD), do que mais atrasa para o que menos, 4. **sem estoque** considerando o alternativo (reserva da carteira), com o motivo. Aviso quando o CTLR não é de hoje ou faltam os feriados do ano |
| **Sem estoque** | Todos os pedidos em aberto sem estoque (qualquer data de entrada): o que **colocar na máquina**, **programar**, o que está em máquina e **vai atrasar**, com dias até a data OTD; lead time de estoque sem estoque em destaque |
| **Indicadores** | % no prazo do **OTD** (por mês, categoria, UF e cliente) e do **lead time de estoque** (atendido até o embarque), a partir das fotos gravadas no banco |
| **OTD e lead time** | As dinâmicas din_otd e din_lead_time: resumo + pedidos, com os filtros das segmentações (mês/dia da emissão e do embarque, status, categoria, gestor, UF) |
| **Média de venda** | Média kg/mês por cliente + SKU nos N meses fechados (data base emissão ou embarque), kg por mês, mês atual e em aberto, tendência dos últimos 3 meses, frequência de compra e alerta de carteira acima da média |
| **Simulação da programação** | Cenários de fila: regras (modo do encaixe, sequência de formulação, subida e descida de micra, prazo × formulação, setup, OFs fixas), ajuste à mão, travas, desfazer, Gantt, cenários salvos para comparar e **avaliação** (programação BOA / ATENÇÃO / RUIM, nota e plano de mudanças que tira OFs do atraso sem atrasar quem está no prazo) |
| **Consulta de pedido** | Tudo sobre um pedido numa tela: CTLR (data OTD), pallets do estoque, reserva, encaixe, fila sugerida, planejamento, a simulação em edição e anotações livres no pedido (com usuário e PC; resolver/reabrir/excluir) |
| **Reserva de estoque** | Antes, as OFs em máquina que já têm estoque exato ou alternativo; depois, qual pallet reservar para cada pedido da carteira (exato ou alternativo) e quem fica sem estoque. Exportação nunca usa estoque |
| **Encaixe em máquinas** | Onde produzir os pedidos sem estoque (e, se ligar a opção, os atendidos só por estoque alternativo) em dois modos — **1.1 não atrasar o que já está na máquina** ou **1.2 atender o pedido empurrando a fila**, sempre respeitando a sequência de formulação —, comparação com o outro modo, fila sugerida (com os saltos de micra e a OF de estoque intermediária a gerar) e gráfico de Gantt por máquina |
| **Cadastros** | Rank de formulações, clientes prioritários, regras das máquinas e feriados (edição como planilha) |
| **Configuração** | Pasta por usuário/PC, nomes dos arquivos, parâmetros das regras, módulos e backup |

## O que fica no banco

| Tabela | Conteúdo |
|---|---|
| `formulacoes` | Rank de formulações (menor = mais simples; o alternativo da reserva pode subir N degraus) |
| `clientes_prioritarios` | Clientes especiais que não podem atrasar (parte do nome + material/formulação opcionais) |
| `maquinas` | Regras de cada extrusora: formulações, o que não roda, faixas de micra, peso, tubete e largura |
| `feriados` | Dias não úteis além do fim de semana (entrada do pedido e lead time); carga inicial com os nacionais de 2026–2027 |
| `locais_relatorios` | Pasta dos relatórios por usuário e PC (`*` = qualquer) |
| `arquivos_relatorios` | Nome do arquivo de cada relatório |
| `parametros` | Parâmetros das regras alterados (os padrões estão em `config.py`) |
| `modulos`, `preferencias` | Módulos ativos/ordem e preferências por usuário |
| `tratativas` | Pedidos da lista "pedir nova data" já tratados: nova data combinada, observação, usuário e PC |
| `historico_otd`, `historico_lead` | Fotos do OTD e do lead time de estoque (gravadas só com o CTLR do dia), base dos Indicadores |
| `cenarios_simulacao` | Cenários salvos da simulação (fila, regras, indicadores, escolhido) |
| `auditoria` | Toda alteração em cadastros, locais e parâmetros: antes, depois, usuário e PC |

Na primeira execução os cadastros são carregados dos CSV em `cadastros/` (só com a tabela vazia).
Um **backup automático** do banco é feito por dia em `dados/backup/` (ficam os 30 mais novos); em
Configuração > Banco dá para fazer backup na hora ou baixar o banco.

### Qual pasta é usada

Do mais específico para o mais geral:

1. variável de ambiente `PCP_REPORTS_DIR` (útil para testar com outra pasta);
2. salva para **você neste PC**;
3. salva para **qualquer usuário neste PC**;
4. salva para **você em qualquer PC**;
5. **local geral**;
6. `config.PASTA_PADRAO`.

## Parâmetros das regras

Editáveis em Configuração > Parâmetros (padrões da planilha rev027):

| Parâmetro | Padrão |
|---|---|
| Data OTD = embarque − N dias | 2 |
| Tolerância da reserva sobre o qtde_kg | ±5% |
| Micra aceita no alternativo | ±2 |
| Degraus que o alternativo pode subir no rank | 1 |
| Primeiras OFs fixas de cada máquina no encaixe | 3 |
| Salto de micra: maior diferença entre duas OFs seguidas | 5 µ |
| Encaixar também os pedidos com estoque só alternativo (chave na página do Encaixe e na simulação) | não |
| Dias de tolerância para relatório antigo | 0 |

## Como funciona o cálculo

```
estoque ─┐
carteira ┼─> reserva da carteira ─────────┐
solicit. ┤                                ├─> encaixe em máquina / simulação da programação
CTLR ────┴─> limpeza do CTLR ─> data OTD ─┤
planej. ───> limpeza ─> extrusão stretch ─┘
```

Cada etapa fica em cache pela "assinatura" dos arquivos (caminho + data de gravação + tamanho), pelos
cadastros e pelos parâmetros de que depende. Salvou um relatório novo? A próxima consulta já usa o novo.
Mudou uma máquina? Só o encaixe é refeito. O botão **Reler relatórios** da
barra lateral apaga o cache.

As regras (`core/regras/`) vieram do antigo Guanapack-Flask, conferidas com a planilha Excel, e têm
testes em `tests/`.

## Estrutura

```
app.py                 entrada: banco, menu dos módulos e barra lateral
config.py              relatórios, parâmetros e padrões
iniciar.bat            atalho para abrir o app
core/
  db.py                banco SQLite (esquema, carga inicial, auditoria, backup)
  contexto.py          usuário/PC, pasta dos relatórios, parâmetros, módulos
  relatorios.py        leitura e conferência dos .xls (com cache)
  pipeline.py          cadeia de cálculo em memória (com cache por etapa)
  cadastros.py         validação e gravação dos cadastros
  cenarios.py          cenários salvos da simulação
  ui.py                peças de tela (tabela com busca, Excel, avisos)
  regras/              regras de negócio (puras, testadas)
modulos/               uma página por módulo (registro em modulos/__init__.py)
cadastros/             CSV da carga inicial
dados/                 banco e backups (criado na primeira execução)
tests/                 testes das regras (pytest)
```

### Criar um módulo novo

1. Crie `modulos/meu_modulo.py` usando `ui.ctx()` para pegar os dados (`c.reserva()`, `c.encaixe()`…).
2. Inclua uma linha em `MODULOS` em `modulos/__init__.py`.

## Regras da análise de pedidos (Analise_pedidos rev011)

Em `core/regras/AnalisePedidos.py`, sobre o CTLR já com data OTD e atraso OTD:

- **Status do pedido**: entregue ou faturado = `PEDIDO PRONTO`. Sem reserva/solicitação, a OF do pedido no
  planejamento manda: OF em Não-programadas = `NÃO PROGRAMADA`; OF numa extrusora = `EM MQ - PREV - dd/mm`
  (maior final previsto). Não vale se o pedido já foi produzido ou se as OFs terminaram.
- **Lead time de estoque**: pedido em aberto (fora EM ROMANEIO) com embarque até o **próximo dia útil** depois da
  emissão (emitido na sexta, embarque na segunda entra).
- **Entrada do pedido**: emissão de hoje ou desde o **último dia útil** (na segunda entram sexta, sábado e domingo).
  Dias úteis pulam sábado, domingo e a tabela de feriados.
- **Pedir nova data**: entrou desde o último dia útil e o atraso OTD é ATRASADO ou VAI ATRASAR.
- **Sem estoque**: entrou desde o último dia útil, em aberto sem reserva/solicitação/romaneio, e a reserva da
  carteira não achou estoque exato nem alternativo; pedido fora da carteira do PCP aparece como "não avaliado".
- **Dias de atraso** (rev011): VAI ATRASAR = fim previsto da OF − data OTD; ATRASADO = fim da produção (já produzido)
  ou o maior entre o fim previsto e hoje, − data OTD.
- **Carteira sem estoque** (rev011): todo pedido em aberto sem reserva/solicitação/romaneio e sem estoque na reserva da
  carteira; ação pela OF: sem OF em aberto = colocar na máquina, Não-programadas = programar, em máquina = no prazo ou
  vai atrasar.
- **Histórico** (rev011): OTD = pedidos cuja data OTD passou nos últimos 7 dias; COM ATRASO se ficou ATRASADO em alguma
  atualização. Lead time = cada pedido marcado LEAD TIME ESTOQUE até sair; no prazo = romaneio (ou faturamento) até o
  embarque. Só grava com o CTLR do dia.
- **Média de venda** (rev011): tendência = últimos 3 meses ÷ média − 1; frequência TODO MÊS / FREQUENTE (metade dos
  meses, mín. 2) / ESPORÁDICO; alerta "carteira acima da média" para cliente regular com kg em aberto > 1,5 × a média.
