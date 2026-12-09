"""Pedidos do dia (aba din_hoje da Analise_pedidos): o que precisa de ação hoje, em 4 listas."""
from datetime import datetime

import pandas as pd
import streamlit as st

from core import historico, tratativas, ui
from core.pipeline import FaltaRelatorio
from core.regras.AnalisePedidos import aviso_feriados, pedidos_do_dia, ultimo_dia_util

c = ui.ctx()
ui.cabecalho("Pedidos do dia",
             "Entrada = emissão de hoje ou desde o último dia útil (na segunda entram sexta, sábado e domingo; "
             "feriados em Cadastros). Data OTD: nacional = embarque − "
             f"{c.params['dias_otd']} dias; exportação = dt_otd do planejamento. "
             "Fim prev. OF = maior final previsto das OFs do pedido no planejamento.",
             ("ctlr", "solicitacoes", "planejamento"))

ped = ui.calcular(c.pedidos)
if ped is None:
    st.stop()

# A seção 4 precisa da reserva da carteira (estoque exato e alternativo)
reserva, motivo_reserva = None, ""
try:
    reserva = c.reserva()
except FaltaRelatorio as e:
    motivo_reserva = str(e)
except Exception as e:  # erro de regra na reserva: mostra as outras listas mesmo assim
    motivo_reserva = f"erro na reserva da carteira: {e}"

hoje = pd.Timestamp(c.hoje)
try:                                    # foto do OTD e do lead time para os indicadores (rev011)
    historico.registrar(ped, str(c.chave_atraso), hoje, c.situacao["ctlr"].get("salvo_em"))
except Exception as e:  # o histórico não pode derrubar a página
    st.caption(f"Não foi possível gravar o histórico dos indicadores: {e}")
listas = pedidos_do_dia(ped, reserva, tratativas.chaves_tratadas())
ultimo = ultimo_dia_util(hoje.date(), c.feriados)
salvo = c.situacao["ctlr"].get("salvo_em")
st.caption(f"Hoje {hoje:%d/%m/%Y} · entram as emissões desde {ultimo:%d/%m/%Y}"
           + (f" · CTLR do ERP de {salvo:%d/%m/%Y %H:%M}" if salvo else "")
           + f" · calculado às {datetime.now():%H:%M}")
# rev011: CTLR de outro dia deixa as listas de entrada e lead time erradas sem ninguém perceber
if salvo is not None and pd.Timestamp(salvo).normalize() < hoje:
    st.error(f"O CTLR é de {salvo:%d/%m/%Y}, não de hoje: exporte o relatório de novo do ERP antes de usar "
             "estas listas (a entrada do pedido e o lead time dependem dele).")
if aviso := aviso_feriados(c.feriados, hoje):
    st.warning(aviso)

k = st.columns(5)
k[0].metric("Pedir nova data", ui.num(len(listas["pedir_nova_data"])),
            help=f"entraram desde o último dia útil e vão atrasar; {len(listas['pedir_nova_data_tratados'])} já tratados")
k[1].metric("Atrasados (OTD)", ui.num((ped["atraso_otd"] == "ATRASADO").sum()))
k[2].metric("Vão atrasar", ui.num(len(listas["vai_atrasar"])))
k[3].metric("Lead time de estoque", ui.num((ped["lead_time"] == "LEAD TIME ESTOQUE").sum()),
            help=f"{len(listas['lead_time'])} entraram desde o último dia útil")
k[4].metric("Sem estoque (com alternativo)", ui.num(len(listas["sem_estoque"])) if reserva is not None else "—",
            help="entraram desde o último dia útil")

COLUNAS = {"entrada_pedido": "Entrada", "dia_emissao": "Emissão", "dia_embarque": "Embarque", "data_otd": "Data OTD",
           "final_prev_of": "Fim prev. OF", "num_prog": "Prog", "num_ped": "Pedido", "nome_cli": "Cliente",
           "desc_tecnica": "Produto", "status_pedido": "Status do pedido", "atraso_otd": "Atraso OTD",
           "cod_ft": "Formulação", "peso_entrega": "Peso (kg)", "dias_atraso_otd": "Dias de atraso"}
FORMATO = {
    **{n: st.column_config.DateColumn(n, format="DD/MM/YYYY") for n in ("Emissão", "Embarque", "Data OTD", "Fim prev. OF")},
    "Peso (kg)": st.column_config.NumberColumn("Peso (kg)", format="localized"),
    "Prog": st.column_config.NumberColumn("Prog", format="%d"),
    "Pedido": st.column_config.NumberColumn("Pedido", format="%d"),
    "Produto": st.column_config.TextColumn("Produto", width="large"),
    "Estoque (por que não tem)": st.column_config.TextColumn("Estoque (por que não tem)", width="large"),
    "Estoque": st.column_config.TextColumn("Estoque", width="medium"),
    "Dias de atraso": st.column_config.NumberColumn("Dias de atraso", format="%d", help="dias depois da data OTD"),
}


def secao(chave: str, cor: str, titulo: str, explicacao: str, extra: dict | None = None, tirar: tuple = ()):
    df = listas[chave]
    kg = pd.to_numeric(df["peso_entrega"], errors="coerce").sum()
    resumo = f"{len(df)} pedido{'' if len(df) == 1 else 's'}" + (f", {ui.kg(kg)}" if len(df) else "")
    st.markdown(f"#### :{cor}[{titulo}] ({resumo})")
    st.caption(explicacao)
    if df.empty:
        st.caption("Nenhum pedido.")
        return
    cols = {k: v for k, v in {**COLUNAS, **(extra or {})}.items() if k not in tirar}
    mostrar = df[[col for col in cols if col in df]].rename(columns=cols)
    ui.tabela(mostrar, chave, f"hoje_{chave}", busca=False, colunas=FORMATO)


def secao_pedir_nova_data():
    """Lista 1 com a marcação "já pedi" (rev011): o pedido marcado sai da lista e vai para as tratativas."""
    df = listas["pedir_nova_data"]
    kg = pd.to_numeric(df["peso_entrega"], errors="coerce").sum()
    n_trat = len(listas["pedir_nova_data_tratados"])
    resumo = f"{len(df)} pedido{'' if len(df) == 1 else 's'}" + (f", {ui.kg(kg)}" if len(df) else "")
    st.markdown(f"#### :red[1. PEDIR NOVA DATA] ({resumo})")
    st.caption("Entraram desde o último dia útil e vão atrasar: pedir a mudança da data em até 24 h. Marque "
               "“Já pedi” e salve: o pedido sai da lista" + (f" ({n_trat} já tratado{'s' if n_trat > 1 else ''}, "
               "ver abaixo)." if n_trat else "."))
    if df.empty:
        st.caption("Nenhum pedido.")
    else:
        mostrar = df[[col for col in COLUNAS if col in df and col != "dias_atraso_otd"]].rename(columns=COLUNAS)
        mostrar.insert(0, "Já pedi", False)
        editado = st.data_editor(ui.arrow(mostrar), hide_index=True, width="stretch", key="hoje_pnd_editor",
                                 disabled=[col for col in mostrar.columns if col != "Já pedi"],
                                 column_config={**FORMATO, "Já pedi": st.column_config.CheckboxColumn("Já pedi")})
        marcados = editado[editado["Já pedi"]]
        if len(marcados):
            with st.form("hoje_pnd_form", border=True):
                st.markdown(f"Marcar **{len(marcados)}** pedido(s) como tratados")
                a, b = st.columns([1, 3])
                nova = a.date_input("Nova data combinada (opcional)", value=None, format="DD/MM/YYYY")
                obs = b.text_input("Observação (opcional)", placeholder="ex.: cliente aceitou embarque dia 20")
                if st.form_submit_button("Salvar", type="primary"):
                    n = tratativas.incluir(list(zip(marcados["Pedido"], marcados["Prog"])), nova, obs)
                    st.success(f"{n} pedido(s) marcados como tratados.")
                    st.rerun()
    if n_trat:
        with st.expander(f"Já tratados ({n_trat})"):
            trat = tratativas.listar()
            trat["chave"] = trat["num_pedido"].astype(str) + "|" + trat["prog"].astype(str)
            ultimo_trat = trat.drop_duplicates("chave")[["chave", "nova_data", "observacao", "usuario", "criado_em"]]
            t = listas["pedir_nova_data_tratados"].assign(
                chave=lambda d: d["num_ped"].astype("Int64").astype(str) + "|" + d["num_prog"].astype("Int64").astype(str))
            t = t.merge(ultimo_trat, on="chave", how="left")
            cols = {**{k: v for k, v in COLUNAS.items() if k != "dias_atraso_otd"}, "nova_data": "Nova data combinada",
                    "observacao": "Observação", "usuario": "Tratado por", "criado_em": "Tratado em"}
            ui.tabela(t[[col for col in cols if col in t]].rename(columns=cols), "pedir_nova_data_tratados",
                      "hoje_pnd_trat", busca=False, colunas=FORMATO)


secao_pedir_nova_data()
secao("lead_time", "orange", "2. LEAD TIME DE ESTOQUE",
      "Entraram desde o último dia útil com embarque até o próximo dia útil depois da entrada: atender com estoque. "
      "Coluna Estoque: o que a reserva da carteira achou (sem estoque aqui é o caso mais urgente).",
      {"estoque": "Estoque"}, tirar=("dias_atraso_otd",))
secao("vai_atrasar", "blue", "3. VAI ATRASAR",
      "OF em máquina com final previsto depois da data OTD, do que mais atrasa para o que menos "
      "(Dias de atraso = fim previsto da OF − data OTD).")
if reserva is None:
    st.markdown("#### :violet[4. MATERIAL SEM ESTOQUE (considerando alternativo)]")
    st.info(f"Não dá para montar esta lista agora: {motivo_reserva}. Ela usa a reserva da carteira "
            "(estoque de pallets + carteira de pedidos).")
else:
    secao("sem_estoque", "violet", "4. MATERIAL SEM ESTOQUE (considerando alternativo)",
          "Entraram desde o último dia útil, em aberto sem reserva nem solicitação, e a reserva da carteira não achou "
          "estoque exato nem alternativo: depende de máquina, avaliar a troca da data. Pedido fora da carteira do "
          "PCP (ex.: aguardando aprovação) aparece como “não avaliado”.",
          {"motivo_estoque": "Estoque (por que não tem)"}, tirar=("dias_atraso_otd",))
    st.page_link("modulos/sem_estoque.py", label="Ver todos os pedidos em aberto sem estoque (candidatos para a máquina)",
                 icon=":material/precision_manufacturing:")
