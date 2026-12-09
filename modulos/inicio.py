"""Início: situação dos relatórios e atalhos para a análise de pedidos, a simulação, a reserva e o encaixe."""
from datetime import datetime

import streamlit as st

from core import contexto, ui

c = ui.ctx()
hora = datetime.now().hour
saudacao = "Bom dia" if hora < 12 else "Boa tarde" if hora < 18 else "Boa noite"
st.title(f"{saudacao}, {contexto.usuario().split('.')[0].title()}")
st.caption(f"Guanapack PCP · pedidos e programação das máquinas · {datetime.now():%d/%m/%Y} · relatórios em `{c.pasta}`")

# ------------------------------------------------------------------ relatórios
colunas = st.columns(len(c.situacao))
for col, s in zip(colunas, c.situacao.values()):
    with col.container(border=True):
        st.markdown(f"{ui.ICONE_SITUACAO[s['situacao']]} **{s['titulo']}**")
        st.caption(s["mensagem"])

erros_rel = [s for s in c.situacao.values() if s["situacao"] == "ERRO"]
if erros_rel:
    st.warning(f"{len(erros_rel)} relatório(s) com problema. A simulação e o encaixe precisam de todos eles. "
               "Salve os relatórios na pasta ou ajuste o local em **Configuração**.")

# ------------------------------------------------------------------ atalhos
st.subheader("Pedidos")
p1, p2, p3 = st.columns(3)
with p1.container(border=True):
    st.page_link("modulos/pedidos_dia.py", label="**Pedidos do dia**", icon=":material/today:")
    st.caption("O que entrou desde o último dia útil e precisa de ação: pedir nova data, lead time de estoque, "
               "vai atrasar e sem estoque.")
with p2.container(border=True):
    st.page_link("modulos/pedidos_otd.py", label="**OTD e lead time**", icon=":material/schedule:")
    st.caption("Atrasados e que vão atrasar pela data OTD, e os pedidos de lead time de estoque, com filtros.")
with p3.container(border=True):
    st.page_link("modulos/media_venda.py", label="**Média de venda**", icon=":material/bar_chart:")
    st.caption("Média kg/mês por cliente e SKU nos últimos meses fechados.")
q1, q2, _ = st.columns(3)
with q1.container(border=True):
    st.page_link("modulos/sem_estoque.py", label="**Sem estoque**", icon=":material/precision_manufacturing:")
    st.caption("Todos os pedidos em aberto sem estoque: o que colocar na máquina e o que pode atrasar.")
with q2.container(border=True):
    st.page_link("modulos/indicadores.py", label="**Indicadores**", icon=":material/monitoring:")
    st.caption("% no prazo do OTD e do lead time de estoque ao longo dos meses.")

st.subheader("Montar a programação")
a, r, b = st.columns(3)
with a.container(border=True):
    st.page_link("modulos/simulacao.py", label="**Simulação da programação**", icon=":material/tune:")
    st.caption("Escolha as regras, gere a sugestão de fila, mexa à mão (posição e máquina), trave OFs e "
               "compare cenários salvos.")
with r.container(border=True):
    st.page_link("modulos/reserva.py", label="**Reserva de estoque**", icon=":material/inventory_2:")
    st.caption("Qual pallet reservar para cada pedido da carteira; quem fica sem estoque vai para o encaixe.")
with b.container(border=True):
    st.page_link("modulos/encaixe.py", label="**Encaixe em máquinas**", icon=":material/view_timeline:")
    st.caption("Onde produzir os pedidos sem estoque, a fila sugerida de cada máquina e o gráfico de Gantt.")
st.page_link("modulos/consulta.py", label="Consultar um pedido (tudo sobre ele numa tela)", icon=":material/search:")
st.caption("Regras das máquinas e rank das formulações em **Cadastros**; pasta e parâmetros em **Configuração**.")
