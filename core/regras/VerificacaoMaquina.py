"""
Verificação de estoque das OFs em máquina (roda ANTES da reserva da carteira, pedido do usuário em 26/11/2026).

Para cada OF de extrusão stretch que ainda tem saldo a produzir (programada, em produção ou não
programada), confere se o estoque DISPONIVEL já tem o produto, para o PCP decidir se tira a OF da
máquina e atende pelo estoque:

- Exato: mesma formulação, micra, família, largura, peso e peso do tubete (mesma regra da reserva).
- Alternativo: micra até ±TOLERANCIA_MICRA OU formulação até MAX_DEGRAUS_FORMULACAO degraus acima no
  rank, nunca os dois ao mesmo tempo; PCR só com PCR. Fica o produto alternativo com mais kg.
- Saldo livre: de cada produto sai antes o que já foi solicitado (igual à reserva). Kanban de cliente
  prioritário só conta para OF desse cliente.
- As OFs são vistas em ordem (início previsto; as não programadas por último, pela dt_otd). Quando o
  estoque cobre a OF (pelo menos qtde × (1 − TOLERANCIA_QTD)), os pallets mais parados são separados para
  ela e não contam para as OFs seguintes; assim duas OFs não ficam com o mesmo pallet.
- Exportação nunca usa estoque: OF de pedido de exportação (mercado da carteira ou CFOP 7xxx / UF "EX"
  do CTLR) aparece como EXPORTAÇÃO e não consome nada.

Situação (coluna verificacao):
    EXATO COBRE        o estoque exato atende o saldo da OF
    ALTERNATIVO COBRE  só um produto alternativo atende
    PARCIAL            há estoque (exato ou alternativo), mas menos que o saldo da OF
    SEM ESTOQUE        nada elegível
    EXPORTAÇÃO         pedido de exportação: não usa estoque
    NÃO VERIFICADA     faltam características (micra, formulação fora do rank...)
"""
import unicodedata

import pandas as pd

from core.regras import ReservaCarteira as RC
from core.regras.LimpezaCtlrPedidos import normalizar_desc_tecnica
from core.regras.LimpezaDataframe import extrair_familia, parse_dimensoes
from core.regras.LimpezaPlanejamento import MAQUINA_NAO_PROGRAMADA, so_programacao_stretch
from core.regras.Prioridade import ListaPrioritarios

EXATO_COBRE = "EXATO COBRE"
ALTERNATIVO_COBRE = "ALTERNATIVO COBRE"
PARCIAL = "PARCIAL"
SEM_ESTOQUE = "SEM ESTOQUE"
EXPORTACAO = "EXPORTAÇÃO"
NAO_VERIFICADA = "NÃO VERIFICADA"

SITUACOES_ABERTAS = ("PROGRAMADA", "EM PRODUÇÃO", "NÃO PROGRAMADA")

COLUNAS_SAIDA = ['maquina', 'id_of', 'situacao_of', 'pedido', 'seq_prog', 'cliente', 'id_pa', 'produto',
                 'grupo_form', 'inicio_prev', 'final_prev', 'saldo_kg', 'verificacao', 'kg_exato',
                 'pallets_exato', 'kg_alternativo', 'alternativo', 'pallets_sugeridos', 'observacao']


def _sem_acento(texto) -> str:
    if texto is None or (not isinstance(texto, str) and pd.isna(texto)):
        return ""
    t = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in t if not unicodedata.combining(c)).upper().strip()


def eh_exportacao_mercado(mercado) -> bool:
    """Coluna mercado da carteira: "Exportação", "Externo", "Mercado Externo", "EX"... (Nacional = não)."""
    m = _sem_acento(mercado)
    return m == "EX" or any(p in m for p in ("EXPORT", "EXTERN", "INTERNACIONAL"))


def _chave(pedido, prog) -> str:
    ped = pd.to_numeric(pd.Series([pedido]), errors="coerce").astype("Int64").astype(str)[0]
    prg = pd.to_numeric(pd.Series([prog]), errors="coerce").astype("Int64").astype(str)[0]
    return f"{ped}|{prg}"


def pedidos_exportacao(df_carteira: pd.DataFrame | None, df_ctlr: pd.DataFrame | None = None) -> set[str]:
    """Chaves pedido|prog dos pedidos de exportação (e "pedido|*" para valer em qualquer programação)."""
    chaves: set[str] = set()
    if df_carteira is not None and not df_carteira.empty and 'mercado' in df_carteira:
        exp = df_carteira[df_carteira['mercado'].map(eh_exportacao_mercado)]
        for ped, prg in zip(exp['num_pedido'], exp['prog']):
            chaves.add(_chave(ped, prg))
            chaves.add(_chave(ped, None).split("|")[0] + "|*")
    if df_ctlr is not None and not df_ctlr.empty and 'num_ped' in df_ctlr:
        from core.regras.AtrasoOtd import eh_exportacao
        exp = df_ctlr[eh_exportacao(df_ctlr)]
        for ped, prg in zip(exp['num_ped'], exp['num_prog']):
            chaves.add(_chave(ped, prg))
            chaves.add(_chave(ped, None).split("|")[0] + "|*")
    return chaves


def eh_pedido_exportacao(pedido, prog, chaves: set[str]) -> bool:
    if pedido is None or pd.isna(pedido):
        return False
    chave = _chave(pedido, prog)
    return chave in chaves or chave.split("|")[0] + "|*" in chaves


def _ofs_em_maquina(plan: pd.DataFrame) -> pd.DataFrame:
    ofs = so_programacao_stretch(plan)
    if ofs is None or ofs.empty:
        return pd.DataFrame()
    ofs = ofs[ofs['situacao_of'].isin(SITUACOES_ABERTAS) & (pd.to_numeric(ofs['saldo_kg'], errors='coerce') > 0)]
    ofs = ofs[ofs['produto'].astype(str).str.upper().str.contains('STRETCH', regex=False)].copy()
    nao_prog = ofs['maquina'].astype(str).str.strip().str.upper() == MAQUINA_NAO_PROGRAMADA.upper()
    ofs['_ordem_np'] = nao_prog.astype(int)
    ofs['_ordem_data'] = ofs['inicio_prev'].where(~nao_prog, ofs.get('dt_otd'))
    return ofs.sort_values(['_ordem_np', '_ordem_data', 'id_of'], na_position='last', kind='mergesort')


def _como_pedido(of, prioritarios: ListaPrioritarios) -> pd.Series:
    desc = normalizar_desc_tecnica(str(of['produto']))
    dims = parse_dimensoes(desc)
    form = of.get('grupo_form')
    if form is None or pd.isna(form) or not str(form).strip():
        form = of.get('formulacao')
    cliente = f"{of.get('cliente') or ''} {of.get('cliente_razao_social') or ''}".strip()
    return pd.Series({
        'qtde_kg': float(of['saldo_kg']), 'familia': extrair_familia(desc), 'largura': dims['largura'],
        'micra': dims['micra'], 'peso': dims['peso'],
        'peso_tubete': 0.0 if pd.isna(dims['peso_tubete']) else dims['peso_tubete'],
        'formulacao_norm': RC._normalizar_formulacao(form),
        'linhas_cliente': prioritarios.linhas_do_cliente(cliente),
    })


def _pallets_ate(grupo: pd.DataFrame, minimo: float, livre: float) -> list:
    """Pallets mais parados primeiro até chegar no mínimo, sem passar do saldo livre do produto."""
    escolhidos, total = [], 0.0
    for idx, linha in grupo.sort_values(['dias_parado', 'id_pallet'], ascending=[False, True]).iterrows():
        kg = float(linha['peso_liquido'] or 0)
        if kg <= 0 or total + kg > livre + RC._EPS:
            continue
        escolhidos.append(idx)
        total += kg
        if total >= minimo - RC._EPS:
            break
    return escolhidos


def verificar_estoque_maquina(plan: pd.DataFrame, df_estoque: pd.DataFrame, rank_formulacao: dict[str, int],
                              df_carteira: pd.DataFrame | None = None, df_solicitacoes: pd.DataFrame | None = None,
                              prioritarios: ListaPrioritarios | None = None,
                              df_ctlr: pd.DataFrame | None = None) -> pd.DataFrame:
    """Uma linha por OF em máquina com o estoque exato e alternativo disponível (ver o cabeçalho).

    plan: planejamento já limpo (processar_dataframe_planejamento). df_estoque: estoque limpo.
    """
    ofs = _ofs_em_maquina(plan)
    if ofs.empty:
        return pd.DataFrame(columns=COLUNAS_SAIDA)
    lista = prioritarios or ListaPrioritarios([])
    pallets = RC.preparar_pallets(df_estoque, lista)
    solicitado = (RC.estoque_solicitado(df_carteira, df_solicitacoes)
                  if df_carteira is not None and not df_carteira.empty else {})
    total_por_produto = pallets.groupby(pallets['id_pa'].map(RC._id_produto))['peso_liquido'].sum()
    saldo = {k: total_por_produto[k] - v for k, v in solicitado.items() if k in total_por_produto.index}
    exportacao = pedidos_exportacao(df_carteira, df_ctlr)

    linhas = []
    for _, of in ofs.iterrows():
        saida = {c: of.get(c) for c in COLUNAS_SAIDA[:12]}
        saida.update({'verificacao': SEM_ESTOQUE, 'kg_exato': 0.0, 'pallets_exato': 0, 'kg_alternativo': 0.0,
                      'alternativo': None, 'pallets_sugeridos': None, 'observacao': None})
        linhas.append(saida)

        if eh_pedido_exportacao(of['pedido'], of['seq_prog'], exportacao):
            saida['verificacao'] = EXPORTACAO
            saida['observacao'] = "exportação não usa estoque: produzir em máquina"
            continue

        ped = _como_pedido(of, lista)
        motivos = [m for m in RC._validar_pedido(ped, rank_formulacao) if not m.startswith("quantidade")]
        if motivos:
            saida['verificacao'] = NAO_VERIFICADA
            saida['observacao'] = "; ".join(motivos)
            continue

        cand, _ = RC._candidatos(ped, pallets, rank_formulacao, kanban_liberado=False)
        if cand.empty:
            continue
        minimo = ped['qtde_kg'] * (1 - RC.TOLERANCIA_QTD)
        cand['exato'] = (cand['dif_micra'].abs() < RC._EPS) & (cand['outra_form'] == 0)

        def livre_de(id_pa, grupo):
            return min(grupo['peso_liquido'].sum(), max(saldo.get(RC._id_produto(id_pa), RC.SEM_LIMITE), 0))

        exato = cand[cand['exato']]
        kg_exato = sum(livre_de(i, g) for i, g in exato.groupby('id_pa')) if not exato.empty else 0.0
        saida['kg_exato'] = round(kg_exato, 1)
        saida['pallets_exato'] = len(exato)

        melhor_alt, kg_alt = None, 0.0
        for id_pa, g in cand[~cand['exato']].groupby('id_pa'):
            kg = livre_de(id_pa, g)
            if kg > kg_alt:
                melhor_alt, kg_alt = id_pa, kg
        if melhor_alt is not None:
            primeira = cand[cand['id_pa'] == melhor_alt].iloc[0]
            saida['kg_alternativo'] = round(kg_alt, 1)
            saida['alternativo'] = RC._descrever_alternativo(primeira, ped)

        # Qual estoque usar: exato primeiro; senão o alternativo com mais kg
        usar = None
        if kg_exato >= minimo - RC._EPS:
            saida['verificacao'] = EXATO_COBRE
            usar = exato
        elif kg_alt >= minimo - RC._EPS:
            saida['verificacao'] = ALTERNATIVO_COBRE
            usar = cand[cand['id_pa'] == melhor_alt]
        elif kg_exato > 0 or kg_alt > 0:
            saida['verificacao'] = PARCIAL
            falta = ped['qtde_kg'] - max(kg_exato, kg_alt)
            saida['observacao'] = f"faltam {falta:,.0f} kg para cobrir o saldo da OF"
        if usar is None:
            continue

        escolhidos = []
        for id_pa, g in usar.groupby('id_pa', sort=False):
            livre = saldo.get(RC._id_produto(id_pa), RC.SEM_LIMITE)
            ja = pallets.loc[escolhidos, 'peso_liquido'].sum() if escolhidos else 0.0
            novos = _pallets_ate(g, minimo - ja, livre)
            escolhidos += novos
            if livre != RC.SEM_LIMITE:
                saldo[RC._id_produto(id_pa)] = livre - pallets.loc[novos, 'peso_liquido'].sum()
            if pallets.loc[escolhidos, 'peso_liquido'].sum() >= minimo - RC._EPS:
                break
        pallets.loc[escolhidos, 'disponivel'] = False
        total = pallets.loc[escolhidos, 'peso_liquido'].sum()
        saida['pallets_sugeridos'] = ", ".join(pallets.loc[escolhidos, 'id_pallet']) or None
        saida['observacao'] = (f"{len(escolhidos)} pallet(s), {total:,.0f} kg: avaliar tirar a OF da máquina"
                               + (" (OF já em produção)" if of['situacao_of'] == "EM PRODUÇÃO" else ""))

    return pd.DataFrame(linhas, columns=COLUNAS_SAIDA)
