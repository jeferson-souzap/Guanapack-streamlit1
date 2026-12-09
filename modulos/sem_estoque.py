"""Pedidos em aberto sem estoque (aba din_sem_estoque da Analise_pedidos rev011): os candidatos a ir para a
máquina e os que podem atrasar, de qualquer data de entrada."""
import pandas as pd
import streamlit as st

from core import ui
from core.pipeline import FaltaRelatorio
from core.regras.AnalisePedidos import (AGUARDANDO, COLOCAR_NA_MAQUINA, EM_MAQUINA_ATRASA, EM_MAQUINA_OK, LEAD_TIME,
                                        PROGRAMAR, carteira_sem_estoque)

c = ui.ctx()
ui.cabecalho("Pedidos sem estoque (candidatos para a máquina)",
             "Todos os pedidos em aberto, sem reserva, solicitação nem romaneio, para os quais a reserva da carteira "
             "não achou estoque exato nem alternativo. Ação pela situação da OF no planejamento: sem OF = colocar na "
             "máquina; OF em Não-programadas = programar; OF em máquina = no prazo ou vai atrasar (fim previsto "
             "depois da data OTD). \"Sem OF em aberto\" inclui a OF já terminada ou a produção parcial que não cobriu o pedido. Dias até OTD negativo = a data OTD já passou.",
             ("ctlr", "solicitacoes", "planejamento", "carteira", "estoque"))

ped = ui.calcular(c.pedidos)
if ped is None:
    st.stop()
try:
    reserva = c.reserva()
except FaltaRelatorio as e:
    st.info(f"Esta lista usa a reserva da carteira: {e}.")
    st.stop()

df = carteira_sem_estoque(ped, reserva, c.hoje)
kg = lambda d: pd.to_numeric(d["peso_entrega"], errors="coerce").sum()  # noqa: E731

k = st.columns(5)
for col, (acao, rotulo) in zip(k, [(COLOCAR_NA_MAQUINA, "Colocar na máquina"), (PROGRAMAR, "Programar"),
                                    (EM_MAQUINA_ATRASA, "Em máquina, vai atrasar"), (EM_MAQUINA_OK, "Em máquina, no prazo"),
                                    (AGUARDANDO, "Aguardando aprovação")]):
    parte = df[df["acao"] == acao]
    col.metric(rotulo, ui.num(len(parte)), help=ui.kg(kg(parte)))
lead = df[df["lead_time"] == LEAD_TIME]
if len(lead):
    st.error(f"{len(lead)} pedido(s) de LEAD TIME DE ESTOQUE sem estoque ({ui.kg(kg(lead))}): só saem no prazo "
             "se entrarem na máquina já.")

f1, f2, f3 = st.columns(3)
acoes = f1.multiselect("Ação", sorted(df["acao"].dropna().unique()), key="sem_acao")
if acoes:
    df = df[df["acao"].isin(acoes)]
so_atraso = f2.toggle("Só os que atrasam ou já passaram da data OTD", key="sem_atraso")
if so_atraso:
    df = df[(df["atraso_otd"].isin(["ATRASADO", "VAI ATRASAR"])) | (df["dias_ate_otd"] < 0)]
so_lead = f3.toggle("Só lead time de estoque", key="sem_lead")
if so_lead:
    df = df[df["lead_time"] == LEAD_TIME]

COLUNAS = {"acao": "Ação", "data_otd": "Data OTD", "dias_ate_otd": "Dias até OTD", "dia_embarque": "Embarque",
           "dia_emissao": "Emissão", "num_prog": "Prog", "num_ped": "Pedido", "nome_cli": "Cliente",
           "desc_tecnica": "Produto", "cod_ft": "Formulação", "status_pedido": "Status do pedido",
           "final_prev_of": "Fim prev. OF", "atraso_otd": "Atraso OTD", "dias_atraso_otd": "Dias de atraso",
           "lead_time": "Lead time", "peso_entrega": "Peso (kg)", "motivo_estoque": "Estoque (por que não tem)"}
FORMATO = {
    **{n: st.column_config.DateColumn(n, format="DD/MM/YYYY") for n in ("Data OTD", "Embarque", "Emissão", "Fim prev. OF")},
    "Dias até OTD": st.column_config.NumberColumn("Dias até OTD", format="%d"),
    "Dias de atraso": st.column_config.NumberColumn("Dias de atraso", format="%d"),
    "Peso (kg)": st.column_config.NumberColumn("Peso (kg)", format="localized"),
    "Prog": st.column_config.NumberColumn("Prog", format="%d"),
    "Pedido": st.column_config.NumberColumn("Pedido", format="%d"),
    "Produto": st.column_config.TextColumn("Produto", width="large"),
    "Estoque (por que não tem)": st.column_config.TextColumn("Estoque (por que não tem)", width="large"),
}
st.caption(f"{len(df)} linha(s), {ui.kg(kg(df))}")
ui.tabela(df[[col for col in COLUNAS if col in df]].rename(columns=COLUNAS), "sem_estoque", "sem_lista", colunas=FORMATO)
