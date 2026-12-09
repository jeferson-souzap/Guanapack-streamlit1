"""Fotos do OTD e do lead time de estoque no banco (análise de pedidos rev011).

O CTLR só mostra a situação de hoje; para medir o % no prazo ao longo do tempo, cada cálculo dos pedidos
atualiza as tabelas historico_otd e historico_lead (regras em AnalisePedidos.historico_otd/historico_lead).
Só grava com o CTLR do dia. Roda uma vez por CTLR + dia (meta 'historico_pedidos'), então abrir as páginas várias vezes não pesa.
"""
import pandas as pd

from core import db
from core.regras.AnalisePedidos import COLUNAS_HIST_LEAD, COLUNAS_HIST_OTD, historico_lead, historico_otd


def ler(tabela: str) -> pd.DataFrame:
    assert tabela in ("historico_otd", "historico_lead")
    return db.consultar_df(f"SELECT * FROM {tabela}")


def _gravar(c, tabela: str, df: pd.DataFrame, colunas: list[str]):
    c.execute(f"DELETE FROM {tabela}")
    if df.empty:
        return
    linhas = df[colunas].astype(object).where(df[colunas].notna(), None).values.tolist()
    c.executemany(f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES ({', '.join('?' * len(colunas))})", linhas)


def registrar(pedidos: pd.DataFrame, assinatura: str, hoje, ctlr_salvo_em=None) -> bool:
    """Atualiza as duas fotos com o CTLR calculado; não faz nada se já rodou com esta assinatura. True se gravou.
    Com o CTLR de outro dia (ctlr_salvo_em antes de hoje) não grava: a foto sairia errada (pedido que já saiu
    apareceria em aberto e atrasado)."""
    if ctlr_salvo_em is not None and pd.Timestamp(ctlr_salvo_em).normalize() < pd.Timestamp(hoje).normalize():
        return False
    marca = f"{assinatura}|{pd.Timestamp(hoje):%Y-%m-%d}"
    feito = db.consultar("SELECT valor FROM meta WHERE chave = 'historico_pedidos'")
    if feito and feito[0]["valor"] == marca:
        return False
    otd = historico_otd(ler("historico_otd"), pedidos, hoje)
    lead = historico_lead(ler("historico_lead"), pedidos, hoje)
    with db.conectar() as c:
        _gravar(c, "historico_otd", otd, COLUNAS_HIST_OTD)
        _gravar(c, "historico_lead", lead, COLUNAS_HIST_LEAD)
        c.execute("INSERT OR REPLACE INTO meta (chave, valor) VALUES ('historico_pedidos', ?)", (marca,))
    return True
