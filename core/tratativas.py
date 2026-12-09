"""Tratativas dos pedidos da lista PEDIR NOVA DATA (análise de pedidos rev011).

Quem pediu a mudança da data marca o pedido como tratado (com a nova data combinada, se já tiver) e ele sai
da lista 1 da aba Pedidos do dia. Fica o histórico: quem, quando e o que foi combinado.
"""
import pandas as pd

from core import db
from core.contexto import pc, usuario


def listar() -> pd.DataFrame:
    return db.consultar_df("SELECT * FROM tratativas ORDER BY criado_em DESC")


def chaves_tratadas() -> frozenset:
    """"pedido|prog" de todos os pedidos já tratados (mesma chave do AtrasoOtd._chave)."""
    return frozenset(f"{int(r['num_pedido'])}|{int(r['prog'])}"
                     for r in db.consultar("SELECT DISTINCT num_pedido, prog FROM tratativas"))


def incluir(pedidos: list[tuple[int, int]], nova_data=None, observacao: str = "") -> int:
    """Marca os pedidos (pedido, prog) como tratados. Devolve quantos foram gravados."""
    data = None if nova_data is None or pd.isna(nova_data) else pd.Timestamp(nova_data).strftime("%Y-%m-%d")
    obs = (observacao or "").strip() or None
    feitos = 0
    with db.conectar() as c:
        for pedido, prog in pedidos:
            c.execute("INSERT INTO tratativas (num_pedido, prog, nova_data, observacao, usuario, pc, criado_em) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)", (int(pedido), int(prog), data, obs, usuario(), pc(), db.agora()))
            feitos += 1
    return feitos


def excluir(id_tratativa: int):
    db.executar("DELETE FROM tratativas WHERE id = ?", (int(id_tratativa),))
