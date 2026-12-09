"""OTD e lead time (abas din_otd e din_lead_time da Analise_pedidos): resumo + pedidos, com os filtros das
segmentações da planilha (mês/dia da emissão e do embarque, status, categoria, gestor e UF)."""
import pandas as pd
import streamlit as st

from core import ui
from core.regras.AnalisePedidos import LEAD_TIME

c = ui.ctx()
ui.cabecalho("OTD e lead time",
             f"Data OTD: nacional = embarque − {c.params['dias_otd']} dias; exportação = dt_otd do planejamento. "
             "ATRASADO = a data OTD passou e a OF não terminou (ou produziu depois dela, no mês corrente); "
             "VAI ATRASAR = OF em máquina com final previsto depois da data OTD. Lead time de estoque = pedido em "
             "aberto com embarque até o próximo dia útil depois da emissão.",
             ("ctlr", "solicitacoes", "planejamento"))

ped = ui.calcular(c.pedidos)
if ped is None:
    st.stop()

# ------------------------------------------------------------------ filtros (segmentações da planilha)
FILTROS = [("mes_emissao", "Mês da emissão"), ("dia_emissao", "Dia da emissão"), ("mes_embarque", "Mês do embarque"),
           ("dia_embarque", "Dia do embarque"), ("status_pedido", "Status do pedido"), ("categoria", "Categoria"),
           ("gestor", "Gestor"), ("uf", "UF")]


def _texto_filtro(s: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(s):
        return s.dt.strftime("%d/%m/%Y").fillna("(vazio)")
    return s.fillna("(vazio)").astype(str)


with st.expander("Filtros", expanded=False):
    cols = st.columns(4)
    filtrado = ped
    for i, (coluna, rotulo) in enumerate(FILTROS):
        if coluna not in ped:
            continue
        valores = _texto_filtro(ped[coluna])
        if coluna.startswith("dia_"):
            ordem = sorted(valores.unique(), key=lambda v: pd.to_datetime(v, dayfirst=True, errors="coerce"),
                           reverse=True)
        else:
            ordem = sorted(valores.unique(), reverse=coluna.startswith("mes_"))
        escolhidos = cols[i % 4].multiselect(rotulo, ordem, key=f"otd_f_{coluna}")
        if escolhidos:
            filtrado = filtrado[_texto_filtro(filtrado[coluna]).isin(escolhidos)]

kg = lambda df: pd.to_numeric(df["peso_entrega"], errors="coerce")  # noqa: E731

COLUNAS = {"atraso_otd": "Atraso OTD", "data_otd": "Data OTD", "dia_embarque": "Embarque", "dia_emissao": "Emissão",
           "final_prev_of": "Fim prev. OF", "num_ped": "Pedido", "num_prog": "Prog", "nome_cli": "Cliente",
           "desc_tecnica": "Produto", "status_pedido": "Status do pedido", "gestor": "Gestor", "cod_ft": "Formulação",
           "peso_entrega": "Peso entrega (kg)", "dias_atraso_otd": "Dias de atraso"}
FORMATO = {
    **{n: st.column_config.DateColumn(n, format="DD/MM/YYYY") for n in ("Data OTD", "Embarque", "Emissão", "Fim prev. OF")},
    "Peso entrega (kg)": st.column_config.NumberColumn("Peso entrega (kg)", format="localized"),
    "Pedido": st.column_config.NumberColumn("Pedido", format="%d"),
    "Prog": st.column_config.NumberColumn("Prog", format="%d"),
    "Dias de atraso": st.column_config.NumberColumn("Dias de atraso", format="%d", help="dias depois da data OTD"),
    "Produto": st.column_config.TextColumn("Produto", width="large"),
}


def resumo(df: pd.DataFrame, por: str, rotulo: str) -> pd.DataFrame:
    r = df.assign(_kg=kg(df)).groupby(por, dropna=False).agg(**{"Qtd pedidos": ("num_ped", "size"),
                                                                "Peso entrega (kg)": ("_kg", "sum")})
    r = r.reset_index().rename(columns={por: rotulo})
    total = pd.DataFrame([{rotulo: "Total geral", "Qtd pedidos": r["Qtd pedidos"].sum(),
                           "Peso entrega (kg)": r["Peso entrega (kg)"].sum()}])
    return pd.concat([r, total], ignore_index=True)


def lista(df: pd.DataFrame, campos: list[str], ordem: list[str], nome: str, chave: str, crescente=True):
    mostrar = df.sort_values(ordem, ascending=crescente, kind="mergesort")[[c for c in campos if c in df]].rename(columns=COLUNAS)
    ui.tabela(mostrar, nome, chave, colunas=FORMATO)


aba_otd, aba_lead = st.tabs(["Atraso OTD", "Lead time de estoque"])

with aba_otd:
    otd = filtrado[filtrado["atraso_otd"].isin(["ATRASADO", "VAI ATRASAR"])]
    k = st.columns(4)
    for col, sit in zip(k[:2], ["ATRASADO", "VAI ATRASAR"]):
        parte = otd[otd["atraso_otd"] == sit]
        col.metric(sit.capitalize(), ui.num(len(parte)), help=ui.kg(kg(parte).sum()))
    if otd.empty:
        st.caption("Nenhum pedido atrasado ou para atrasar com esses filtros.")
    else:
        e, d = st.columns([1, 3])
        with e:
            st.markdown("**Resumo**")
            st.dataframe(resumo(otd, "atraso_otd", "Atraso OTD"), hide_index=True, width="stretch",
                         column_config={"Peso entrega (kg)": st.column_config.NumberColumn(format="localized")})
        with d:
            st.markdown("**Pedidos**")
            lista(otd, ["atraso_otd", "dias_atraso_otd", "data_otd", "dia_embarque", "num_ped", "num_prog", "nome_cli",
                        "desc_tecnica", "status_pedido", "final_prev_of", "gestor", "peso_entrega"],
                  ["atraso_otd", "dias_atraso_otd", "data_otd", "dia_embarque", "num_ped"], "atraso_otd", "otd_lista",
                  [True, False, True, True, True])

with aba_lead:
    lead = filtrado[filtrado["lead_time"] == LEAD_TIME]
    k = st.columns(4)
    k[0].metric("Pedidos", ui.num(len(lead)), help=ui.kg(kg(lead).sum()))
    if lead.empty:
        st.caption("Nenhum pedido de lead time de estoque com esses filtros.")
    else:
        e, d = st.columns([1, 3])
        with e:
            st.markdown("**Resumo por status**")
            st.dataframe(resumo(lead, "status_pedido", "Status do pedido"), hide_index=True, width="stretch",
                         column_config={"Peso entrega (kg)": st.column_config.NumberColumn(format="localized")})
        with d:
            st.markdown("**Pedidos**")
            lista(lead, ["dia_embarque", "dia_emissao", "num_ped", "num_prog", "nome_cli", "desc_tecnica",
                         "status_pedido", "gestor", "peso_entrega"],
                  ["dia_embarque", "dia_emissao", "num_ped"], "lead_time", "lead_lista")
