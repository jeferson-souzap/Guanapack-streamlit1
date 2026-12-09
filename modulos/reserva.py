"""Reserva da carteira: antes, as OFs em máquina que já têm estoque; depois, qual pallet do estoque reservar
para cada pedido (exato ou alternativo). Exportação nunca usa estoque."""
import streamlit as st

from core import ui
from core.pipeline import FaltaRelatorio
from core.regras.ReservaCarteira import MOTIVO_EXPORTACAO

c = ui.ctx()
p = c.params
ui.cabecalho("Reserva de estoque",
             f"Tolerância de quantidade ±{p['tolerancia_qtd']:.0%} · micra ±{p['tolerancia_micra']:g} · "
             f"alternativo sobe até {p['max_degraus_formulacao']} degrau(s) no rank de formulação. "
             "Clientes prioritários são atendidos primeiro. Pedido de exportação não usa estoque (vai para o encaixe).",
             ("carteira", "estoque", "solicitacoes"))

res = ui.calcular(c.reserva)
if res is None:
    st.stop()

com = res["tem_estoque"] == "SIM"
k = st.columns(4)
k[0].metric("Pedidos na carteira", ui.num(len(res)))
k[1].metric("Com estoque", ui.num(com.sum()), help=ui.kg(res.loc[com, "peso_reservado"].sum()))
k[2].metric("Por alternativo", ui.num((res["atendimento"] == "ALTERNATIVO").sum()))
n_exp = int((res["motivo_sem_estoque"] == MOTIVO_EXPORTACAO).sum()) if "motivo_sem_estoque" in res else 0
k[3].metric("Sem estoque", ui.num((~com).sum()),
            help="vão para o Encaixe em máquinas" + (f" · {n_exp} de exportação" if n_exp else ""))

aba0, aba1, aba2, aba3 = st.tabs(["OFs em máquina com estoque", "Reservar", "Sem estoque", "Todos"])
with aba0:
    st.caption("Antes da reserva: para cada OF de stretch com saldo a produzir, o estoque DISPONIVEL que já atende "
               "(exato ou alternativo, mesmas regras da reserva). Os pallets separados para uma OF não contam para as "
               "seguintes. OF de exportação não usa estoque.")
    try:
        maq = c.verificacao_maquina()
    except FaltaRelatorio as e:
        maq = None
        st.info(f"Falta: {e}.")
    if maq is not None:
        cont = maq["verificacao"].value_counts()
        cobre = maq["verificacao"].isin(["EXATO COBRE", "ALTERNATIVO COBRE"])
        m = st.columns(4)
        m[0].metric("OFs em máquina", ui.num(len(maq)))
        m[1].metric("Estoque exato cobre", ui.num(cont.get("EXATO COBRE", 0)),
                    help=f"{ui.kg(maq.loc[cobre, 'saldo_kg'].sum())} podem sair da máquina")
        m[2].metric("Alternativo cobre", ui.num(cont.get("ALTERNATIVO COBRE", 0)))
        m[3].metric("Estoque parcial", ui.num(cont.get("PARCIAL", 0)),
                    help=f"{int(cont.get('EXPORTAÇÃO', 0))} OF(s) de exportação")
        ui.tabela(maq, "ofs_em_maquina_estoque", "res_maq")
with aba1:
    ui.tabela(res[com], "reserva", "res_sim", colunas={
        "pallets_reservados": st.column_config.TextColumn("pallets reservados", width="large")})
with aba2:
    sem = res[~com]
    if "motivo_sem_estoque" in sem:
        st.bar_chart(sem["motivo_sem_estoque"].fillna("—").value_counts(), horizontal=True)
    ui.tabela(sem, "sem_estoque", "res_nao")
with aba3:
    df = ui.filtro_multi(res, "tipo_venda", "Tipo de venda", "res")
    ui.tabela(df, "carteira_reserva", "res_todos")
