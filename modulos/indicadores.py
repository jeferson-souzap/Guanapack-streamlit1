"""Indicadores de OTD e de lead time de estoque (aba indicadores da Analise_pedidos rev011), a partir das fotos
guardadas no banco a cada cálculo dos pedidos (core/historico.py)."""
import pandas as pd
import streamlit as st

from core import historico, ui
from core.regras.AnalisePedidos import indicadores_lead, indicadores_otd

c = ui.ctx()
ui.cabecalho("Indicadores: OTD e lead time de estoque",
             "OTD: pedidos cuja data OTD já passou; COM ATRASO = ficou ATRASADO em alguma atualização (uma vez "
             "atrasado, fica atrasado), NO PRAZO nos demais casos (inclusive atendido por estoque). Lead time de "
             "estoque: pedido marcado LEAD TIME ESTOQUE é acompanhado até sair; no prazo = romaneio (ou faturamento) "
             "até o dia do embarque. O histórico começa no primeiro dia em que o app calculou os pedidos; cancelados "
             "ficam fora.",
             ("ctlr", "solicitacoes", "planejamento"))

ped = ui.calcular(c.pedidos)
salvo = c.situacao["ctlr"].get("salvo_em")
if salvo is not None and pd.Timestamp(salvo).normalize() < pd.Timestamp(c.hoje):
    st.warning(f"O CTLR é de {salvo:%d/%m/%Y}: o histórico só é gravado com o CTLR do dia.")
if ped is not None:
    try:
        historico.registrar(ped, str(c.chave_atraso), c.hoje, c.situacao["ctlr"].get("salvo_em"))
    except Exception as e:  # o histórico não pode derrubar a página
        st.warning(f"Não foi possível atualizar o histórico: {e}")

otd = historico.ler("historico_otd")
lead = historico.ler("historico_lead")
if otd.empty and lead.empty:
    st.info("Ainda não há histórico. Ele é gravado cada vez que os pedidos são calculados (abra esta página ou "
            "Pedidos do dia com o CTLR do dia).")
    st.stop()

PCT = st.column_config.NumberColumn(format="%.1f%%")
FMT = {"% no prazo": PCT, "% kg no prazo": PCT, "Kg": st.column_config.NumberColumn(format="localized")}


def bloco(t, titulo, nome, chave):
    st.markdown(f"**{titulo}**")
    if t.empty:
        st.caption("Sem dados.")
    else:
        st.dataframe(t.round({"% no prazo": 1, "% kg no prazo": 1, "Kg": 0}), hide_index=True, width="stretch",
                     column_config=FMT)


aba1, aba2, aba3 = st.tabs(["OTD", "Lead time de estoque", "Histórico (pedidos)"])
with aba1:
    mes = indicadores_otd(otd, "mes")
    if len(mes) > 1:
        total = mes.iloc[-1]
        a, b, d = st.columns(3)
        a.metric("OTD (pedidos no prazo)", f"{total['% no prazo']:.1f}%".replace(".", ","),
                 help=f"{int(total['No prazo'])} de {int(total['Pedidos'])} pedidos")
        b.metric("OTD em kg", f"{total['% kg no prazo']:.1f}%".replace(".", ","))
        d.metric("Pedidos com atraso", ui.num(int(total["Com atraso"])))
    bloco(mes, "Por mês da data OTD", "otd_mes", "ind_otd_mes")
    e, f = st.columns(2)
    with e:
        bloco(indicadores_otd(otd, "categoria"), "Por categoria", "otd_cat", "ind_otd_cat")
    with f:
        bloco(indicadores_otd(otd, "uf"), "Por UF", "otd_uf", "ind_otd_uf")
    bloco(indicadores_otd(otd, "cliente"), "Por cliente (mais atrasos primeiro)", "otd_cli", "ind_otd_cli")
with aba2:
    mes = indicadores_lead(lead, "mes")
    if len(mes) > 1:
        total = mes.iloc[-1]
        a, b, d = st.columns(3)
        a.metric("Lead time atendido no prazo", f"{total['% no prazo']:.1f}%".replace(".", ","),
                 help=f"{int(total['No prazo'])} de {int(total['Pedidos'])} pedidos")
        b.metric("Em kg", f"{total['% kg no prazo']:.1f}%".replace(".", ","))
        d.metric("Em aberto agora", ui.num(int(lead["resultado"].isin(["EM ABERTO", "ATRASADO (em aberto)"]).sum())))
    bloco(mes, "Por mês do embarque", "lead_mes", "ind_lead_mes")
    bloco(indicadores_lead(lead, "categoria"), "Por categoria", "lead_cat", "ind_lead_cat")
with aba3:
    st.markdown("**OTD**")
    ui.tabela(otd.sort_values("data_otd", ascending=False), "historico_otd", "ind_hist_otd")
    st.markdown("**Lead time de estoque**")
    ui.tabela(lead.sort_values("embarque", ascending=False), "historico_lead", "ind_hist_lead")
