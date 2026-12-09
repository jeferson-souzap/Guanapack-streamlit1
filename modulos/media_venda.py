"""Média de venda por cliente e SKU (aba media_venda da Analise_pedidos)."""
import streamlit as st

from core import ui
from core.regras.AnalisePedidos import ACIMA_DA_MEDIA, MESES_PT, media_venda

c = ui.ctx()
ui.cabecalho("Média de venda por cliente e SKU",
             "Kg de peso_entrega por mês, nos meses fechados antes do mês atual. Fica de fora: cancelado, NF anulada, "
             "fechado sem NF, amostra, bonificação e transferência. Média kg/mês = kg no período ÷ meses do período "
             "(mês sem pedido conta como zero). Kg em aberto = pedidos ainda não atendidos. Tendência = últimos 3 meses "
             "contra a média; Frequência = em quantos meses comprou; Alerta carteira = kg em aberto acima de 1,5 × "
             "a média (ou carteira sem histórico).",
             ("ctlr", "solicitacoes"))

ped = ui.calcular(c.pedidos)
if ped is None:
    st.stop()

a, b, _ = st.columns([1, 1, 2])
meses = a.number_input("Meses fechados", min_value=1, max_value=24, step=1, value=int(c.params["media_meses"]),
                       help="Padrão em Configuração > Parâmetros")
base = b.radio("Data base", ["Emissão", "Embarque"], horizontal=True,
               index=1 if int(c.params["media_por_embarque"]) else 0)

tab, info = media_venda(ped, int(meses), base == "Embarque", hoje=c.hoje)


def _mes(d):
    return f"{MESES_PT[d.month - 1]}/{d:%Y}"


st.caption(f"Período: {_mes(info['inicio'])} a {_mes(info['fim'])} ({info['meses']} meses fechados, pela data de "
           f"{base.lower()}) · {info['linhas']:,} linhas cliente × SKU".replace(",", "."))
if info["dados_incompletos"]:
    st.warning(f"O CTLR só tem dados a partir de {info['menor_data']:%d/%m/%Y}, então a média fica menor que a real.")

alerta = tab["Alerta carteira"] == ACIMA_DA_MEDIA
if alerta.any():
    st.warning(f"{int(alerta.sum())} cliente × SKU com a carteira em aberto acima de 1,5 × a média mensal: pico de "
               "demanda, vale programar antes (filtre por Alerta carteira).")

f1, f2, f3, f4 = st.columns(4)
tab = ui.filtro_multi(tab, "Categoria", "Categoria", "media", f1)
tab = ui.filtro_multi(tab, "UF", "UF", "media", f2)
tab = ui.filtro_multi(tab, "Frequência", "Frequência", "media", f3)
tab = ui.filtro_multi(tab, "Alerta carteira", "Alerta carteira", "media", f4)

numero = st.column_config.NumberColumn(format="localized")
formato = {col: numero for col in tab.columns if col.startswith("kg ") or col.startswith("Kg ") or col.startswith("Média")}
formato["Tendência %"] = st.column_config.NumberColumn(
    "Tendência %", format="%+.0f%%", help="média dos 3 últimos meses fechados ÷ média do período − 1")
formato["Último pedido"] = st.column_config.DateColumn("Último pedido", format="DD/MM/YYYY")
formato["Cliente"] = st.column_config.TextColumn("Cliente", width="medium")
formato["SKU (desc. técnica)"] = st.column_config.TextColumn("SKU (desc. técnica)", width="large")
ui.tabela(tab.round({col: 0 for col in formato if col in tab and col.lower().startswith(("kg", "média"))}),
          "media_venda", "media", colunas=formato)
