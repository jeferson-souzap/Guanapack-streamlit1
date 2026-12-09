"""
Análise de pedidos: as mesmas regras da planilha Analise_pedidos (rev010), sobre o CTLR já com data OTD
e atraso OTD (AtrasoOtd).

Colunas acrescentadas ao CTLR (calcular_colunas):
- status_pedido    refinado pela OF do pedido no planejamento (rev007, decisão do usuário em 01/12/2026):
                   pedido sem reserva/solicitação (EM CARTEIRA ou AGUARDANDO APROVAÇÃO) com OF em
                   "Não-programadas" -> "NÃO PROGRAMADA"; com OF numa extrusora -> "EM MQ - PREV - dd/mm"
                   (dd/mm = maior final_prev). Não vale se o pedido já foi produzido (peso_prod > 0) ou se
                   todas as OFs terminaram. (ENTREGUE e FATURADO viram PEDIDO PRONTO já na limpeza do CTLR.)
- lead_time        "LEAD TIME ESTOQUE": pedido em aberto (fora EM ROMANEIO) com embarque até o próximo dia
                   útil depois da emissão (rev010). Ex.: emitido na sexta, embarque no sábado ou na segunda.
- entrada_pedido   "HOJE", "ONTEM" ou o dia da semana ("SEXTA"...) quando a emissão é do último dia útil
                   para cá (na segunda entram sexta, sábado e domingo); dias úteis pulam os feriados.
- final_prev_of    maior final previsto das OFs do pedido no planejamento.
- alerta_24h       "PEDIR NOVA DATA": entrou desde o último dia útil e vai atrasar (ATRASADO/VAI ATRASAR).
- mes_emissao, dia_emissao, mes_embarque, dia_embarque  ("2026-11" e a data sem hora), para os filtros.
- categoria        família da descrição técnica ("MANUAL", "BLUE MANUAL"...).
- dias_atraso_otd  (rev011) quantos dias passa da data OTD: VAI ATRASAR = fim previsto da OF − data OTD;
                   ATRASADO = fim da produção (prev_prod) − data OTD se já produziu, senão o maior entre o fim
                   previsto da OF e hoje − data OTD. Vazio quando está OK.

pedidos_do_dia() monta as listas da aba din_hoje; carteira_sem_estoque() a aba din_sem_estoque (rev011);
media_venda() a aba media_venda; historico_otd()/historico_lead() e indicadores_*() a aba indicadores (rev011).
"""
from datetime import date, timedelta

import numpy as np
import pandas as pd

from core.regras.AtrasoOtd import ATRASADO, VAI_ATRASAR, _chave, _dia
from core.regras.LimpezaPlanejamento import MAQUINA_NAO_PROGRAMADA

LEAD_TIME = "LEAD TIME ESTOQUE"
PEDIR_NOVA_DATA = "PEDIR NOVA DATA"
NAO_PROGRAMADA = "NÃO PROGRAMADA"
PREFIXO_EM_MQ = "EM MQ - PREV - "
FORA_DA_CARTEIRA = "não está na carteira do PCP: estoque não avaliado"

STATUS_EM_ABERTO_FIXOS = ("AGUARDANDO APROVAÇÃO", "EM CARTEIRA", NAO_PROGRAMADA, "SOLICITAÇÃO DE RESERVA",
                          "RESERVADO", "EM ROMANEIO")
DIAS_SEMANA = ("SEGUNDA", "TERÇA", "QUARTA", "QUINTA", "SEXTA", "SÁBADO", "DOMINGO")


# ===================================================================== dias úteis

def _feriados(feriados) -> set[date]:
    saida = set()
    for f in feriados or ():
        d = pd.to_datetime(f, errors="coerce", dayfirst=isinstance(f, str) and "/" in f)
        if pd.notna(d):
            saida.add(d.date())
    return saida


def dia_util(d: date, feriados: set[date]) -> bool:
    return d.weekday() < 5 and d not in feriados


def ultimo_dia_util(hoje: date, feriados) -> date:
    """Último dia útil antes de hoje (pula sábado, domingo e feriados). Quarta depois de feriado na terça -> segunda."""
    fer = feriados if isinstance(feriados, set) else _feriados(feriados)
    d = hoje - timedelta(days=1)
    while not dia_util(d, fer):
        d -= timedelta(days=1)
    return d


def proximo_dia_util(d: date, feriados) -> date:
    """Próximo dia útil depois de d. Sexta -> segunda; segunda -> terça."""
    fer = feriados if isinstance(feriados, set) else _feriados(feriados)
    d = d + timedelta(days=1)
    while not dia_util(d, fer):
        d += timedelta(days=1)
    return d


def status_em_aberto(status: pd.Series) -> pd.Series:
    """Pedido ainda não atendido: aguardando aprovação, em carteira, em máquina, OF não programada,
    solicitação de reserva, reservado ou em romaneio."""
    s = status.astype(str)
    return s.isin(STATUS_EM_ABERTO_FIXOS) | s.str.startswith(PREFIXO_EM_MQ)


# ===================================================================== OFs do pedido

def ofs_por_pedido(plan: pd.DataFrame) -> pd.DataFrame:
    """Por pedido|prog: maior final_prev, todas terminadas, alguma OF numa máquina e alguma não programada."""
    colunas = ["final_prev", "todas_terminadas", "em_maquina", "nao_programada"]
    if plan is None or plan.empty:
        return pd.DataFrame(columns=colunas)
    p = plan[pd.to_numeric(plan["pedido"], errors="coerce").notna()].copy()
    if p.empty:
        return pd.DataFrame(columns=colunas)
    p["chave"] = _chave(p["pedido"], p["seq_prog"])
    p["final_prev_d"] = _dia(p["final_prev"])
    p["terminada"] = _dia(p["final_real"]).notna()
    p["nao_prog"] = p["maquina"].astype(str).str.strip().str.upper() == MAQUINA_NAO_PROGRAMADA
    g = p.groupby("chave")
    return pd.DataFrame({
        "final_prev": g["final_prev_d"].max(),
        "todas_terminadas": g["terminada"].all(),
        "em_maquina": g["nao_prog"].apply(lambda s: (~s).any()),
        "nao_programada": g["nao_prog"].any(),
    })


# ===================================================================== colunas do CTLR

def calcular_colunas(ctlr: pd.DataFrame, plan: pd.DataFrame, feriados=(), hoje=None) -> pd.DataFrame:
    """CTLR (com data_otd e atraso_otd) + as colunas da análise de pedidos (ver o cabeçalho)."""
    hoje = pd.Timestamp(hoje if hoje is not None else pd.Timestamp.now()).normalize()
    fer = _feriados(feriados)
    df = ctlr.copy()
    chave = _chave(df["num_ped"], df["num_prog"])

    ofs = ofs_por_pedido(plan)
    of = ofs.reindex(chave.values)
    of.index = df.index
    of["final_prev"] = pd.to_datetime(of["final_prev"])      # sem OF nenhuma vem como object

    # Status pela OF (só para quem ainda não tem reserva, solicitação, romaneio, NF...)
    produzido = pd.to_numeric(df.get("peso_prod"), errors="coerce").fillna(0) > 0
    sem_estoque_pedido = df["status_pedido"].isin(["EM CARTEIRA", "AGUARDANDO APROVAÇÃO"])
    pode = sem_estoque_pedido & ~produzido & of["todas_terminadas"].notna() & ~of["todas_terminadas"].fillna(False).astype(bool)
    nao_prog = pode & of["nao_programada"].fillna(False).astype(bool)
    em_mq = pode & ~nao_prog & of["em_maquina"].fillna(False).astype(bool) & of["final_prev"].notna()
    df.loc[nao_prog, "status_pedido"] = NAO_PROGRAMADA
    df.loc[em_mq, "status_pedido"] = PREFIXO_EM_MQ + of.loc[em_mq, "final_prev"].dt.strftime("%d/%m")

    # Datas sem hora, mês e dia (filtros)
    emissao = _dia(df["dt_emissao"])
    embarque = _dia(df["embarque"])
    df["dia_emissao"] = emissao
    df["mes_emissao"] = emissao.dt.strftime("%Y-%m")
    df["dia_embarque"] = embarque
    df["mes_embarque"] = embarque.dt.strftime("%Y-%m")
    df["final_prev_of"] = of["final_prev"]
    if "tipo_familia_teste" in df:
        df["categoria"] = df["tipo_familia_teste"]

    # Lead time de estoque: embarque até o próximo dia útil depois da emissão
    aberto = status_em_aberto(df["status_pedido"]) & (df["status_pedido"] != "EM ROMANEIO")
    limite = emissao.map(lambda d: pd.Timestamp(proximo_dia_util(d.date(), fer)) if pd.notna(d) else pd.NaT)
    limite = pd.to_datetime(limite)
    df["lead_time"] = np.where(aberto & embarque.notna() & limite.notna() & (embarque <= limite), LEAD_TIME, None)

    # Entrada do pedido: desde o último dia útil
    ultimo = pd.Timestamp(ultimo_dia_util(hoje.date(), fer))
    dentro = emissao.notna() & (emissao >= ultimo) & (emissao <= hoje)

    def _rotulo(d):
        if d == hoje:
            return "HOJE"
        if d == hoje - pd.Timedelta(days=1):
            return "ONTEM"
        return DIAS_SEMANA[d.weekday()]

    df["entrada_pedido"] = None
    df.loc[dentro, "entrada_pedido"] = emissao[dentro].map(_rotulo)

    vai_atrasar = df["atraso_otd"].isin([ATRASADO, VAI_ATRASAR]) if "atraso_otd" in df else False
    df["alerta_24h"] = np.where(dentro & vai_atrasar, PEDIR_NOVA_DATA, None)
    df["dias_atraso_otd"] = dias_atraso_otd(df, hoje)
    return df


def dias_atraso_otd(df: pd.DataFrame, hoje) -> pd.Series:
    """Quantos dias o pedido passa da data OTD (ver o cabeçalho); NaN quando está OK."""
    hoje = pd.Timestamp(hoje).normalize()
    if "atraso_otd" not in df or "data_otd" not in df:
        return pd.Series(np.nan, index=df.index)
    otd = pd.to_datetime(df["data_otd"], errors="coerce").dt.normalize()
    prev_of = pd.to_datetime(df["final_prev_of"], errors="coerce")
    produzido = pd.to_numeric(df.get("peso_prod"), errors="coerce").fillna(0) > 0
    prev_prod = _dia(df["prev_prod"]) if "prev_prod" in df else pd.Series(pd.NaT, index=df.index)
    aberto_fim = prev_of.where(prev_of > hoje, hoje)                      # max(fim previsto, hoje)
    fim = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    atrasado = df["atraso_otd"] == ATRASADO
    vai = df["atraso_otd"] == VAI_ATRASAR
    fim[vai] = prev_of[vai]
    fim[atrasado] = aberto_fim[atrasado]
    fim[atrasado & produzido & prev_prod.notna()] = prev_prod[atrasado & produzido & prev_prod.notna()]
    return (fim - otd).dt.days.astype("float")


# ===================================================================== pedidos do dia (din_hoje)

def reserva_por_pedido(reserva: pd.DataFrame | None) -> dict:
    """pedido|prog -> "" se a reserva da carteira achou estoque, ou o motivo de não ter. Se o pedido/prog
    tem mais de um produto, basta um sem estoque."""
    if reserva is None or reserva.empty:
        return {}
    chaves = _chave(reserva["num_pedido"], reserva["prog"])
    motivos = np.where(reserva["tem_estoque"].astype(str) == "SIM", "",
                       reserva.get("motivo_sem_estoque", pd.Series(None, index=reserva.index))
                       .fillna("").astype(str).replace("", "sem estoque"))
    mapa: dict = {}
    for k, m in zip(chaves, motivos):
        if k not in mapa or (m and not mapa[k]):
            mapa[k] = m
    return mapa


def _motivos_estoque(df: pd.DataFrame, mapa: dict) -> list[str]:
    return [mapa.get(k, FORA_DA_CARTEIRA) for k in _chave(df["num_ped"], df["num_prog"])]


def texto_estoque(df: pd.DataFrame, mapa: dict | None) -> pd.Series:
    """Coluna "Estoque" das listas: TEM ESTOQUE, o status (já reservado, em romaneio...) ou por que não tem."""
    if mapa is None:
        return pd.Series("reserva da carteira indisponível", index=df.index)
    status = df["status_pedido"].astype(str)
    ja = status.isin(["RESERVADO", "SOLICITAÇÃO DE RESERVA", "EM ROMANEIO"])
    motivos = pd.Series(_motivos_estoque(df, mapa), index=df.index)
    return motivos.where(ja | (motivos != ""), "TEM ESTOQUE").where(~ja, status)


def pedidos_do_dia(ctlr: pd.DataFrame, reserva: pd.DataFrame | None = None,
                   tratados: set | frozenset = frozenset()) -> dict[str, pd.DataFrame]:
    """As listas da aba din_hoje, já ordenadas:
    1. pedir_nova_data  entrou desde o último dia útil e vai atrasar (pedir a mudança da data em até 24 h), sem os
                        pedidos já tratados (tratados = chaves "pedido|prog" da tabela de tratativas; rev011);
       pedir_nova_data_tratados  os mesmos pedidos que já foram tratados;
    2. lead_time        lead time de estoque que entrou desde o último dia útil (coluna estoque: rev011);
    3. vai_atrasar      OF em máquina com final previsto depois da data OTD, do que mais atrasa para o que menos
                        (dias_atraso_otd; rev011);
    4. sem_estoque      entrou desde o último dia útil, em aberto sem reserva/solicitação/romaneio, e a reserva
                        da carteira não achou estoque nem exato nem alternativo (coluna motivo_estoque). Pedido
                        fora da carteira do PCP (ex.: aguardando aprovação) entra como "não avaliado".
                        Com reserva=None (faltam relatórios) a lista fica vazia.
    """
    entrou = ctlr["entrada_pedido"].notna()
    chaves = _chave(ctlr["num_ped"], ctlr["num_prog"])
    tratado = chaves.isin(set(tratados))
    alerta = ctlr["alerta_24h"] == PEDIR_NOVA_DATA
    mapa = reserva_por_pedido(reserva) if reserva is not None else None
    lead = ctlr[(ctlr["lead_time"] == LEAD_TIME) & entrou].sort_values("embarque", kind="mergesort").copy()
    lead["estoque"] = texto_estoque(lead, mapa)
    listas = {
        "pedir_nova_data": ctlr[alerta & ~tratado].sort_values("data_otd", kind="mergesort"),
        "pedir_nova_data_tratados": ctlr[alerta & tratado].sort_values("data_otd", kind="mergesort"),
        "lead_time": lead,
        "vai_atrasar": ctlr[ctlr["atraso_otd"] == VAI_ATRASAR].sort_values(
            ["dias_atraso_otd", "data_otd"], ascending=[False, True], kind="mergesort"),
    }
    sem = ctlr.iloc[0:0].assign(motivo_estoque=pd.Series(dtype=object))
    if reserva is not None:
        status = ctlr["status_pedido"]
        candidatos = ctlr[entrou & status_em_aberto(status)
                          & ~status.isin(["RESERVADO", "SOLICITAÇÃO DE RESERVA", "EM ROMANEIO"])].copy()
        candidatos["motivo_estoque"] = _motivos_estoque(candidatos, mapa)
        sem = candidatos[candidatos["motivo_estoque"] != ""].sort_values("embarque", kind="mergesort")
    listas["sem_estoque"] = sem
    return listas


# ===================================================================== carteira sem estoque (din_sem_estoque)

COLOCAR_NA_MAQUINA = "1. COLOCAR NA MÁQUINA (sem OF em aberto)"
PROGRAMAR = "2. PROGRAMAR (OF sem máquina)"
EM_MAQUINA_ATRASA = "3. EM MÁQUINA - VAI ATRASAR"
EM_MAQUINA_OK = "4. EM MÁQUINA - NO PRAZO"
AGUARDANDO = "5. AGUARDANDO APROVAÇÃO"


def carteira_sem_estoque(ctlr: pd.DataFrame, reserva: pd.DataFrame | None, hoje=None) -> pd.DataFrame:
    """Todos os pedidos em aberto (qualquer data de entrada) sem reserva, solicitação nem romaneio e para os
    quais a reserva da carteira não achou estoque exato nem alternativo: são os candidatos a ir para a máquina
    e os que podem atrasar (rev011, pedido do usuário). Colunas novas:
      acao            o que fazer, pela situação da OF (COLOCAR_NA_MAQUINA, PROGRAMAR, EM_MAQUINA_*, AGUARDANDO);
      motivo_estoque  por que a reserva não achou estoque;
      dias_ate_otd    data OTD − hoje (negativo = a data OTD já passou).
    Ordem: ação, data OTD, embarque. Com reserva=None devolve vazio."""
    hoje = pd.Timestamp(hoje if hoje is not None else pd.Timestamp.now()).normalize()
    vazio = ctlr.iloc[0:0].assign(acao=pd.Series(dtype=object), motivo_estoque=pd.Series(dtype=object),
                                  dias_ate_otd=pd.Series(dtype=float))
    if reserva is None:
        return vazio
    status = ctlr["status_pedido"].astype(str)
    df = ctlr[status_em_aberto(ctlr["status_pedido"])
              & ~status.isin(["RESERVADO", "SOLICITAÇÃO DE RESERVA", "EM ROMANEIO"])].copy()
    if df.empty:
        return vazio
    df["motivo_estoque"] = _motivos_estoque(df, reserva_por_pedido(reserva))
    df = df[df["motivo_estoque"] != ""].copy()
    st_ = df["status_pedido"].astype(str)
    atrasa = df["atraso_otd"].isin([ATRASADO, VAI_ATRASAR])
    df["acao"] = np.select(
        [st_.str.startswith(PREFIXO_EM_MQ) & atrasa, st_.str.startswith(PREFIXO_EM_MQ), st_ == NAO_PROGRAMADA,
         st_ == "AGUARDANDO APROVAÇÃO"],
        [EM_MAQUINA_ATRASA, EM_MAQUINA_OK, PROGRAMAR, AGUARDANDO], default=COLOCAR_NA_MAQUINA)
    df["dias_ate_otd"] = (pd.to_datetime(df["data_otd"], errors="coerce").dt.normalize() - hoje).dt.days.astype(float)
    return df.sort_values(["acao", "data_otd", "embarque"], kind="mergesort")


# ===================================================================== histórico e indicadores (rev011)

NO_PRAZO = "NO PRAZO"
COM_ATRASO = "COM ATRASO"
EM_ABERTO = "EM ABERTO"
ATRASADO_ABERTO = "ATRASADO (em aberto)"
CANCELADO = "CANCELADO"
STATUS_FORA = ("CANCELADO", "NF ANULADA", "FECHADO")
DIAS_JANELA_OTD = 7

COLUNAS_HIST_OTD = ["chave", "num_ped", "num_prog", "nome_cli", "produto", "categoria", "uf", "data_otd",
                    "embarque", "peso", "resultado", "dias_atraso", "registrado_em", "atualizado_em"]
COLUNAS_HIST_LEAD = ["chave", "num_ped", "num_prog", "nome_cli", "produto", "categoria", "uf", "emissao",
                     "embarque", "peso", "atendido_em", "resultado", "registrado_em", "atualizado_em"]


def _por_chave(df: pd.DataFrame) -> pd.DataFrame:
    """CTLR agrupado por pedido|prog: dados da 1ª linha, peso somado."""
    d = df.assign(chave=_chave(df["num_ped"], df["num_prog"]),
                  _kg=pd.to_numeric(df["peso_entrega"], errors="coerce").fillna(0))
    g = d.groupby("chave", sort=False)
    out = g.first()
    out["peso"] = g["_kg"].sum()
    return out


def historico_otd(hist: pd.DataFrame | None, ctlr: pd.DataFrame, hoje=None) -> pd.DataFrame:
    """Atualiza a foto do OTD (uma linha por pedido|prog cuja data OTD já passou).

    O CTLR mostra só a situação de hoje, e o atraso de quem já produziu só é marcado no mês corrente (regra do
    BI). Por isso cada atualização guarda o resultado de quem tem a data OTD nos últimos DIAS_JANELA_OTD dias
    antes de hoje (mais para trás o CTLR já não marca o atraso de quem produziu, e sairia tudo "no prazo"):
      COM ATRASO  o atraso_otd ficou ATRASADO em alguma atualização (uma vez atrasado, fica atrasado);
      NO PRAZO    nos demais casos (inclusive atendido por estoque);
      CANCELADO   o pedido foi cancelado / NF anulada / fechado sem NF depois de entrar (sai do indicador).
    """
    hoje = pd.Timestamp(hoje if hoje is not None else pd.Timestamp.now()).normalize()
    agora = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M")
    hist = (pd.DataFrame(columns=COLUNAS_HIST_OTD) if hist is None or hist.empty else hist.copy()).set_index("chave", drop=False)
    otd = pd.to_datetime(ctlr["data_otd"], errors="coerce").dt.normalize()
    inicio = hoje - pd.Timedelta(days=DIAS_JANELA_OTD)
    janela = ctlr[otd.notna() & (otd < hoje) & (otd >= inicio)]
    if janela.empty:
        return hist.reset_index(drop=True)
    j = janela.assign(_atr=(janela["atraso_otd"] == ATRASADO), _fora=janela["status_pedido"].isin(STATUS_FORA),
                      _dias=janela.get("dias_atraso_otd"))
    g = _por_chave(j)
    grp = j.assign(chave=_chave(j["num_ped"], j["num_prog"])).groupby("chave", sort=False)
    g["_atr"] = grp["_atr"].any()
    g["_fora"] = grp["_fora"].all()
    g["_dias"] = grp["_dias"].max()
    resultado = np.where(g["_fora"], CANCELADO, np.where(g["_atr"], COM_ATRASO, NO_PRAZO))
    novo = pd.DataFrame({
        "chave": g.index, "num_ped": g["num_ped"].values, "num_prog": g["num_prog"].values,
        "nome_cli": g["nome_cli"].values, "produto": g["desc_tecnica"].values, "categoria": g.get("categoria"),
        "uf": g.get("uf"), "data_otd": pd.to_datetime(g["data_otd"]).dt.strftime("%Y-%m-%d").values,
        "embarque": _dia(g["embarque"]).dt.strftime("%Y-%m-%d").values, "peso": g["peso"].values,
        "resultado": resultado, "dias_atraso": g["_dias"].values, "registrado_em": agora, "atualizado_em": agora,
    }).set_index("chave", drop=False)
    for k, r in novo.iterrows():
        if k not in hist.index:
            hist.loc[k] = r[COLUNAS_HIST_OTD]
            continue
        antes = hist.at[k, "resultado"]
        depois = r["resultado"]
        if antes == COM_ATRASO and depois == NO_PRAZO:
            depois = COM_ATRASO                       # uma vez atrasado, fica atrasado
        for col in ("peso", "nome_cli", "produto", "categoria", "uf", "data_otd", "embarque"):
            hist.at[k, col] = r[col]
        if depois != antes or (pd.notna(r["dias_atraso"]) and r["dias_atraso"] != hist.at[k, "dias_atraso"]):
            hist.at[k, "resultado"] = depois
            if pd.notna(r["dias_atraso"]):
                hist.at[k, "dias_atraso"] = r["dias_atraso"]
            hist.at[k, "atualizado_em"] = agora
    return hist.reset_index(drop=True)[COLUNAS_HIST_OTD]


def historico_lead(hist: pd.DataFrame | None, ctlr: pd.DataFrame, hoje=None) -> pd.DataFrame:
    """Acompanha cada pedido que foi LEAD TIME ESTOQUE até ser atendido.

    Entra quando o CTLR marca lead_time = LEAD TIME ESTOQUE. Depois, a cada atualização:
      NO PRAZO             foi para romaneio/faturado (dt_romaneio, senão dt_faturamento) até o dia do embarque;
      COM ATRASO           foi atendido depois do embarque;
      ATRASADO (em aberto) o embarque já passou e ainda não saiu (continua sendo acompanhado);
      EM ABERTO            ainda dentro do prazo;
      CANCELADO            cancelado, NF anulada ou fechado sem NF (sai do indicador).
    Resultado final (NO PRAZO, COM ATRASO, CANCELADO) não muda mais. Pedido que sumiu do CTLR fica como estava.
    """
    hoje = pd.Timestamp(hoje if hoje is not None else pd.Timestamp.now()).normalize()
    agora = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M")
    hist = (pd.DataFrame(columns=COLUNAS_HIST_LEAD) if hist is None or hist.empty else hist.copy()).set_index("chave", drop=False)
    lead = ctlr[ctlr["lead_time"] == LEAD_TIME]
    if not lead.empty:
        g = _por_chave(lead)
        for k, r in g.iterrows():
            if k in hist.index:
                continue
            hist.loc[k] = {"chave": k, "num_ped": r["num_ped"], "num_prog": r["num_prog"], "nome_cli": r["nome_cli"],
                           "produto": r.get("desc_tecnica"), "categoria": r.get("categoria"), "uf": r.get("uf"),
                           "emissao": _dia(pd.Series([r["dt_emissao"]])).dt.strftime("%Y-%m-%d").iloc[0],
                           "embarque": _dia(pd.Series([r["embarque"]])).dt.strftime("%Y-%m-%d").iloc[0],
                           "peso": r["peso"], "atendido_em": None, "resultado": EM_ABERTO,
                           "registrado_em": agora, "atualizado_em": agora}
    if hist.empty:
        return hist.reset_index(drop=True)[COLUNAS_HIST_LEAD]

    abertos = hist[hist["resultado"].isin([EM_ABERTO, ATRASADO_ABERTO])].index
    if len(abertos):
        c = ctlr.assign(chave=_chave(ctlr["num_ped"], ctlr["num_prog"]))
        c = c[c["chave"].isin(set(abertos))]
        rom = _dia(c["dt_romaneio"]) if "dt_romaneio" in c else pd.Series(pd.NaT, index=c.index)
        fat = _dia(c["dt_faturamento"]) if "dt_faturamento" in c else pd.Series(pd.NaT, index=c.index)
        c = c.assign(_saida=rom.fillna(fat), _fora=c["status_pedido"].isin(STATUS_FORA),
                     _aberto=status_em_aberto(c["status_pedido"]) & (c["status_pedido"] != "EM ROMANEIO"))
        grp = c.groupby("chave")
        info = pd.DataFrame({"saida": grp["_saida"].max(), "fora": grp["_fora"].all(), "aberto": grp["_aberto"].any(),
                             "embarque": grp["embarque"].first()})
        for k, r in info.iterrows():
            emb = pd.to_datetime(hist.at[k, "embarque"], errors="coerce")
            if r["fora"]:
                res, quando = CANCELADO, None
            elif r["aberto"]:
                res, quando = (ATRASADO_ABERTO if pd.notna(emb) and emb < hoje else EM_ABERTO), None
            else:
                quando = r["saida"] if pd.notna(r["saida"]) else hoje
                res = NO_PRAZO if pd.isna(emb) or quando <= emb else COM_ATRASO
            if res != hist.at[k, "resultado"] or quando is not None:
                hist.at[k, "resultado"] = res
                hist.at[k, "atendido_em"] = None if quando is None else pd.Timestamp(quando).strftime("%Y-%m-%d")
                hist.at[k, "atualizado_em"] = agora
    return hist.reset_index(drop=True)[COLUNAS_HIST_LEAD]


def _indicador(df: pd.DataFrame, por: str, rotulo: str, ok: str, ruim: tuple) -> pd.DataFrame:
    kg = pd.to_numeric(df["peso"], errors="coerce").fillna(0)
    d = df.assign(_ok=df["resultado"] == ok, _ruim=df["resultado"].isin(ruim), _kg=kg,
                  _kg_ok=kg.where(df["resultado"] == ok, 0))
    d = d[d["_ok"] | d["_ruim"]]
    colunas = [rotulo, "Pedidos", "No prazo", "Com atraso", "% no prazo", "Kg", "% kg no prazo"]
    if d.empty:
        return pd.DataFrame(columns=colunas)
    g = d.groupby(por, dropna=False).agg(Pedidos=("_ok", "size"), ok=("_ok", "sum"), ruim=("_ruim", "sum"),
                                          Kg=("_kg", "sum"), kg_ok=("_kg_ok", "sum")).reset_index()
    t = pd.DataFrame({rotulo: g[por].fillna("(vazio)"), "Pedidos": g["Pedidos"], "No prazo": g["ok"],
                      "Com atraso": g["ruim"], "% no prazo": 100 * g["ok"] / g["Pedidos"], "Kg": g["Kg"],
                      "% kg no prazo": 100 * g["kg_ok"] / g["Kg"].where(g["Kg"] > 0)})
    total = pd.DataFrame([{rotulo: "Total", "Pedidos": t["Pedidos"].sum(), "No prazo": t["No prazo"].sum(),
                           "Com atraso": t["Com atraso"].sum(),
                           "% no prazo": 100 * t["No prazo"].sum() / max(t["Pedidos"].sum(), 1),
                           "Kg": t["Kg"].sum(),
                           "% kg no prazo": 100 * g["kg_ok"].sum() / g["Kg"].sum() if g["Kg"].sum() else np.nan}])
    return pd.concat([t, total], ignore_index=True)[colunas]


def indicadores_otd(hist: pd.DataFrame, por: str = "mes") -> pd.DataFrame:
    """% de pedidos (e de kg) no prazo do OTD. por = "mes" (da data OTD), "categoria", "cliente" ou "uf"."""
    if hist is None or hist.empty:
        return _indicador(pd.DataFrame(columns=COLUNAS_HIST_OTD), "resultado", "Mês", NO_PRAZO, (COM_ATRASO,))
    df = hist.assign(mes=pd.to_datetime(hist["data_otd"], errors="coerce").dt.strftime("%Y-%m"), cliente=hist["nome_cli"])
    rotulo = {"mes": "Mês (data OTD)", "categoria": "Categoria", "cliente": "Cliente", "uf": "UF"}[por]
    t = _indicador(df, por, rotulo, NO_PRAZO, (COM_ATRASO,))
    if por == "cliente" and len(t) > 1:          # clientes com mais atraso primeiro
        corpo = t.iloc[:-1].sort_values(["Com atraso", "Pedidos"], ascending=[False, False], kind="mergesort")
        t = pd.concat([corpo, t.iloc[-1:]], ignore_index=True)
    return t


def indicadores_lead(hist: pd.DataFrame, por: str = "mes") -> pd.DataFrame:
    """% dos pedidos de lead time de estoque atendidos até o embarque. por = "mes" (do embarque) ou "categoria".
    ATRASADO (em aberto) conta como atraso; EM ABERTO e CANCELADO ficam fora."""
    if hist is None or hist.empty:
        return _indicador(pd.DataFrame(columns=COLUNAS_HIST_LEAD), "resultado", "Mês", NO_PRAZO, (COM_ATRASO,))
    df = hist.assign(mes=pd.to_datetime(hist["embarque"], errors="coerce").dt.strftime("%Y-%m"))
    rotulo = {"mes": "Mês (embarque)", "categoria": "Categoria"}[por]
    return _indicador(df, por, rotulo, NO_PRAZO, (COM_ATRASO, ATRASADO_ABERTO))


def aviso_feriados(feriados, hoje=None) -> str:
    """Aviso quando falta cadastrar os feriados do ano (ou do próximo, a partir de novembro)."""
    hoje = pd.Timestamp(hoje if hoje is not None else pd.Timestamp.now()).normalize()
    anos = {d.year for d in _feriados(feriados)}
    faltam = [a for a in ([hoje.year] + ([hoje.year + 1] if hoje.month >= 11 else [])) if a not in anos]
    if not faltam:
        return ""
    return ("Não há feriados cadastrados para " + " e ".join(map(str, faltam)) +
            ": os dias úteis (entrada do pedido e lead time) vão contar os feriados como dia útil. "
            "Cadastre em Cadastros > Feriados (inclua os municipais).")


# ===================================================================== média de venda (media_venda)

def _texto(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).str.strip()


def _id(s: pd.Series) -> pd.Series:
    """Código como texto sem ".0" (o ERP manda 1234.0 quando a coluna tem vazios)."""
    n = pd.to_numeric(s, errors="coerce")
    return n.astype("Int64").astype(str).where(n.notna(), _texto(s))


def media_venda(ctlr: pd.DataFrame, meses: int = 6, por_embarque: bool = False, hoje=None) -> tuple[pd.DataFrame, dict]:
    """Média kg/mês por cliente + SKU (id_cli + id_prod) nos N meses fechados (o mês atual fica fora).

    Kg = peso_entrega. Fica de fora: CANCELADO, NF ANULADA, FECHADO, operação de amostra, bonificação ou
    transferência e tipo_pedido AMOSTRA. Data base: emissão ou embarque. Média kg/mês = kg no período / N
    (mês sem pedido conta como zero). Entram os pares com venda no período, no mês atual ou com pedido em aberto.
    Devolve (tabela, info) com info = período, linhas e a menor data do CTLR (aviso de dados incompletos).

    Colunas da rev011 (só com mais de 3 meses na média para as duas primeiras):
      Kg/mês últ. 3 meses  média dos 3 últimos meses fechados;
      Tendência %          últ. 3 meses ÷ média do período − 1 (positivo = comprando mais);
      Frequência           TODO MÊS (comprou em todos os meses), FREQUENTE (em pelo menos metade, mín. 2),
                           ESPORÁDICO, SEM VENDA NO PERÍODO;
      Alerta carteira      CARTEIRA ACIMA DA MÉDIA (cliente TODO MÊS ou FREQUENTE com kg em aberto > 1,5 × média
                           kg/mês: pico de demanda, programar antes) ou SEM HISTÓRICO (tem carteira e não comprou
                           no período).
    """
    meses = max(1, min(24, int(meses)))
    hoje = pd.Timestamp(hoje if hoje is not None else pd.Timestamp.now()).normalize()
    ini_atual = hoje.replace(day=1)
    ini_prox = ini_atual + pd.DateOffset(months=1)
    ini = ini_atual - pd.DateOffset(months=meses)

    df = ctlr
    status = _texto(df["status_pedido"])
    oper = _texto(df.get("operacao", pd.Series("", index=df.index))).str.upper()
    tipo = _texto(df.get("tipo_pedido", pd.Series("", index=df.index))).str.upper()
    valido = (~status.isin(["CANCELADO", "NF ANULADA", "FECHADO"])
              & ~oper.str.contains("AMOSTRA|BONIFICA|TRANSFER", regex=True) & (tipo != "AMOSTRA"))
    df = df[valido].copy()
    df["_chave"] = _id(df["id_cli"]) + "|" + _id(df["id_prod"])
    df["_emis"] = _dia(df["dt_emissao"])
    df["_base"] = _dia(df["embarque"]) if por_embarque else df["_emis"]
    df["_kg"] = pd.to_numeric(df["peso_entrega"], errors="coerce").fillna(0)
    df["_periodo"] = (df["_base"] >= ini) & (df["_base"] < ini_atual)
    df["_atual"] = (df["_base"] >= ini_atual) & (df["_base"] < ini_prox)
    df["_aberto"] = status_em_aberto(df["status_pedido"])

    ultimo = df.groupby("_chave")["_emis"].max()
    menor = df["_base"].min()
    usado = df[df["_periodo"] | df["_atual"] | df["_aberto"]]

    nomes_meses = [(ini + pd.DateOffset(months=j)) for j in range(meses)]
    col_mes = {m.strftime("%Y-%m"): "kg " + MESES_PT[m.month - 1] + m.strftime("/%y") for m in nomes_meses}
    colunas = ["Cliente", "Grupo", "Gestor", "UF", "Cód. produto", "SKU (desc. técnica)", "Categoria", "Média kg/mês",
               "Kg no período", "Meses com pedido", "Pedidos no período", "Média kg/pedido", "Último pedido",
               "Kg mês atual", "Kg em aberto", *COLUNAS_MEDIA_NOVAS, *col_mes.values()]
    info = {"inicio": ini, "fim": ini_atual - pd.Timedelta(days=1), "meses": meses, "por_embarque": por_embarque,
            "menor_data": menor, "dados_incompletos": bool(pd.notna(menor) and menor > ini)}
    if usado.empty:
        info["linhas"] = 0
        return pd.DataFrame(columns=colunas), info

    # Dados fixos: da primeira linha do par que entrou (como na planilha)
    fixos = usado.groupby("_chave", sort=False).first()
    per = usado[usado["_periodo"]]
    kg_mes = per.assign(_mes=per["_base"].dt.strftime("%Y-%m")).pivot_table(
        index="_chave", columns="_mes", values="_kg", aggfunc="sum", fill_value=0)
    kg_mes = kg_mes.reindex(columns=list(col_mes), fill_value=0).reindex(fixos.index, fill_value=0)
    total = kg_mes.sum(axis=1)
    pedidos = per.groupby("_chave")["num_ped"].nunique().reindex(fixos.index, fill_value=0)

    t = pd.DataFrame({
        "Cliente": fixos["nome_cli"], "Grupo": fixos.get("grupo_cli"), "Gestor": fixos.get("gestor"),
        "UF": fixos.get("uf"), "Cód. produto": _id(fixos["id_prod"]),
        "SKU (desc. técnica)": fixos.get("desc_tecnica"), "Categoria": fixos.get("categoria"),
        "Média kg/mês": total / meses, "Kg no período": total, "Meses com pedido": (kg_mes != 0).sum(axis=1),
        "Pedidos no período": pedidos, "Média kg/pedido": (total / pedidos.where(pedidos > 0)),
        "Último pedido": ultimo.reindex(fixos.index),
        "Kg mês atual": usado[usado["_atual"]].groupby("_chave")["_kg"].sum().reindex(fixos.index, fill_value=0),
        "Kg em aberto": usado[usado["_aberto"]].groupby("_chave")["_kg"].sum().reindex(fixos.index, fill_value=0),
    })
    # rev011: tendência, frequência e alerta da carteira
    ult = min(3, meses)
    t["Kg/mês últ. 3 meses"] = kg_mes.iloc[:, -ult:].sum(axis=1) / ult if meses > 3 else np.nan
    t["Tendência %"] = (100 * (t["Kg/mês últ. 3 meses"] / t["Média kg/mês"].where(t["Média kg/mês"] > 0) - 1)
                        if meses > 3 else np.nan)
    com = t["Meses com pedido"]
    t["Frequência"] = np.select([com >= meses, com >= max(2, (meses + 1) // 2), com > 0],
                                [TODO_MES, FREQUENTE, ESPORADICO], default=SEM_VENDA)
    media = t["Média kg/mês"]
    aberto = t["Kg em aberto"]
    regular = t["Frequência"].isin([TODO_MES, FREQUENTE])        # esporádico sempre "passa da média"
    t["Alerta carteira"] = np.select([(media <= 0) & (aberto > 0), regular & (aberto > FATOR_ACIMA * media)],
                                     [SEM_HISTORICO, ACIMA_DA_MEDIA], default="")
    t = pd.concat([t, kg_mes.rename(columns=col_mes)], axis=1)
    t = t.sort_values("Média kg/mês", ascending=False, kind="mergesort").reset_index(drop=True)
    info["linhas"] = len(t)
    return t[colunas], info


# rev011: colunas novas da média de venda
FATOR_ACIMA = 1.5
TODO_MES, FREQUENTE, ESPORADICO, SEM_VENDA = "TODO MÊS", "FREQUENTE", "ESPORÁDICO", "SEM VENDA NO PERÍODO"
ACIMA_DA_MEDIA = "CARTEIRA ACIMA DA MÉDIA"
SEM_HISTORICO = "SEM HISTÓRICO"
COLUNAS_MEDIA_NOVAS = ["Kg/mês últ. 3 meses", "Tendência %", "Frequência", "Alerta carteira"]

MESES_PT = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
