"""Testes da verificação de estoque das OFs em máquina e da regra "exportação nunca usa estoque"."""
import pandas as pd

from core.regras.LimpezaDataframe import processar_dataframe_estoque
from core.regras.LimpezaPlanejamento import processar_dataframe_planejamento
from core.regras.ReservaCarteira import SEM_ESTOQUE, sugerir_reservas
from core.regras.VerificacaoMaquina import (ALTERNATIVO_COBRE, EXATO_COBRE, EXPORTACAO, PARCIAL,
                                            SEM_ESTOQUE as V_SEM, eh_exportacao_mercado,
                                            verificar_estoque_maquina)
from tests.test_reserva_carteira import RANK, pallet, pedido, produto

DAVIS = "GNP - Extrusora ST 01 (Davis)"


def of(id_of, kg, formulacao='MN 250%', micra=25, pedido_num=None, inicio='2026-11-27 08:00', maquina=DAVIS):
    return {'tipo_of': 'Extrusão', 'maquina': maquina, 'id_of': id_of, 'firmado': '', 'pedido': pedido_num,
            'seq_prog': 1 if pedido_num else None, 'dt_otd': None, 'cliente': 'CLIENTE TESTE',
            'cliente_razao_social': '', 'id_pa': 1, 'produto': produto(micra), 'grupo_form': formulacao,
            'formulacao': formulacao, 'inicio_prev': inicio, 'final_prev': '2026-11-28 08:00', 'qtde_of': kg,
            'qtde_prog': kg, 'inicio_real': None, 'final_real': None, 'qtde_prod': 0}


def verificar(ofs, pallets, carteira=None, ctlr=None):
    plan = processar_dataframe_planejamento(pd.DataFrame(ofs))
    estoque = processar_dataframe_estoque(pd.DataFrame(pallets))
    cart = pd.DataFrame(carteira) if carteira else None
    return verificar_estoque_maquina(plan, estoque, RANK, cart, None, None, ctlr).set_index('id_of')


def test_exato_cobre_e_separa_pallets():
    r = verificar([of(10, 1000), of(11, 1000, inicio='2026-11-28 08:00')], [pallet(1, 1000)])
    assert r.at[10, 'verificacao'] == EXATO_COBRE
    assert r.at[10, 'kg_exato'] == 1000
    # o pallet ficou com a 1ª OF: a 2ª não conta com ele
    assert r.at[11, 'verificacao'] == V_SEM


def test_alternativo_cobre():
    r = verificar([of(10, 1000)], [pallet(2, 1000, micra=26)])
    assert r.at[10, 'verificacao'] == ALTERNATIVO_COBRE
    assert r.at[10, 'kg_alternativo'] == 1000
    assert 'MICRA 25->26' in r.at[10, 'alternativo']


def test_parcial_mostra_exato_e_alternativo():
    r = verificar([of(10, 3000)], [pallet(1, 1000), pallet(2, 800, formulacao='MO 300%')])
    assert r.at[10, 'verificacao'] == PARCIAL
    assert r.at[10, 'kg_exato'] == 1000 and r.at[10, 'kg_alternativo'] == 800


def test_exportacao_nao_usa_estoque_na_maquina():
    ctlr = pd.DataFrame({'num_ped': [500], 'num_prog': [1], 'cfop': ['7127'], 'uf': ['EX']})
    r = verificar([of(10, 1000, pedido_num=500)], [pallet(1, 1000)], ctlr=ctlr)
    assert r.at[10, 'verificacao'] == EXPORTACAO


def test_mercado_exportacao():
    assert eh_exportacao_mercado('Exportação') and eh_exportacao_mercado('Mercado Externo')
    assert not eh_exportacao_mercado('Nacional') and not eh_exportacao_mercado(None)


def test_reserva_nao_usa_estoque_para_exportacao():
    exp = dict(pedido(1, 1000), mercado='Exportação')
    nac = dict(pedido(2, 1000, embarque='2026-11-11'), mercado='Nacional')
    estoque = processar_dataframe_estoque(pd.DataFrame([pallet(1, 1000)]))
    r = sugerir_reservas(pd.DataFrame([exp, nac]), estoque, RANK).set_index('num_pedido')
    assert r.at[1, 'tem_estoque'] == SEM_ESTOQUE
    assert r.at[1, 'motivo_sem_estoque'] == 'exportação não usa estoque'
    assert r.at[2, 'tem_estoque'] == 'SIM'          # o pallet ficou para o nacional


def test_reserva_exportacao_pelo_ctlr():
    ctlr = pd.DataFrame({'num_ped': [1], 'num_prog': [1], 'cfop': ['7101'], 'uf': ['EX']})
    estoque = processar_dataframe_estoque(pd.DataFrame([pallet(1, 1000)]))
    r = sugerir_reservas(pd.DataFrame([pedido(1, 1000)]), estoque, RANK, df_ctlr=ctlr).set_index('num_pedido')
    assert r.at[1, 'tem_estoque'] == SEM_ESTOQUE
