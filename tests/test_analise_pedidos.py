"""Regras da análise de pedidos (as mesmas da planilha Analise_pedidos rev010)."""
from datetime import date

import pandas as pd

from core.regras.AnalisePedidos import (FORA_DA_CARTEIRA, LEAD_TIME, PEDIR_NOVA_DATA, calcular_colunas,
                                        media_venda, pedidos_do_dia, proximo_dia_util, ultimo_dia_util)

FERIADOS = ("2026-11-20", "2026-12-25")


def ctlr(num, emissao, embarque, status="EM CARTEIRA", atraso="OK", prog=1, peso_prod=0, kg=1000, **extra):
    return {"num_ped": num, "num_prog": prog, "status_pedido": status, "atraso_otd": atraso, "peso_prod": peso_prod,
            "dt_emissao": pd.Timestamp(emissao), "embarque": pd.Timestamp(embarque),
            "data_otd": pd.Timestamp(embarque) - pd.Timedelta(days=2), "peso_entrega": kg,
            "tipo_familia_teste": "MANUAL", **extra}


def of(pedido, maquina="GNP - EXTRUSORA ST 01 (DAVIS)", final_prev="2026-12-10", final_real=None, prog=1):
    return {"pedido": pedido, "seq_prog": prog, "maquina": maquina, "final_prev": pd.Timestamp(final_prev),
            "final_real": pd.Timestamp(final_real) if final_real else pd.NaT}


def calc(linhas, ofs=(), hoje="2026-12-07"):
    df = calcular_colunas(pd.DataFrame(linhas), pd.DataFrame(list(ofs)) if ofs else pd.DataFrame(), FERIADOS, hoje=hoje)
    return df.set_index("num_ped")


def test_dias_uteis_pulam_fim_de_semana_e_feriado():
    assert ultimo_dia_util(date(2026, 12, 7), FERIADOS) == date(2026, 12, 4)      # segunda -> sexta
    assert ultimo_dia_util(date(2026, 11, 23), FERIADOS) == date(2026, 11, 19)    # sexta 20/11 é feriado
    assert proximo_dia_util(date(2026, 12, 4), FERIADOS) == date(2026, 12, 7)     # sexta -> segunda
    assert proximo_dia_util(date(2026, 12, 24), FERIADOS) == date(2026, 12, 28)   # véspera de Natal (sexta 25)


def test_entrada_desde_o_ultimo_dia_util():
    df = calc([ctlr(1, "2026-11-23 10:00", "2026-12-30"), ctlr(2, "2026-11-22", "2026-12-30"),
               ctlr(3, "2026-11-21", "2026-12-30"), ctlr(4, "2026-11-20", "2026-12-30"),
               ctlr(5, "2026-11-19", "2026-12-30"), ctlr(6, "2026-11-18", "2026-12-30")], hoje="2026-11-23")
    assert df["entrada_pedido"].fillna("").tolist() == ["HOJE", "ONTEM", "SÁBADO", "SEXTA", "QUINTA", ""]


def test_lead_time_ate_o_proximo_dia_util():
    df = calc([ctlr(1, "2026-12-04", "2026-12-07"),                       # sexta -> segunda: lead time
               ctlr(2, "2026-12-04", "2026-12-05"),                       # sexta -> sábado
               ctlr(3, "2026-12-04", "2026-12-08"),                       # sexta -> terça: não
               ctlr(4, "2026-12-04", "2026-12-07", status="EM ROMANEIO"),
               ctlr(5, "2026-12-04", "2026-12-07", status="PEDIDO PRONTO"),
               ctlr(6, "2026-12-04", "2026-12-07", status="RESERVADO")])
    assert df["lead_time"].fillna("").tolist() == [LEAD_TIME, LEAD_TIME, "", "", "", LEAD_TIME]


def test_status_pela_of_do_planejamento():
    df = calc([ctlr(1, "2026-12-01", "2026-12-20"), ctlr(2, "2026-12-01", "2026-12-20"),
               ctlr(3, "2026-12-01", "2026-12-20", peso_prod=500), ctlr(4, "2026-12-01", "2026-12-20"),
               ctlr(5, "2026-12-01", "2026-12-20", status="RESERVADO"),
               ctlr(6, "2026-12-01", "2026-12-20", status="AGUARDANDO APROVAÇÃO"), ctlr(7, "2026-12-01", "2026-12-20")],
              [of(1, final_prev="2026-12-09"), of(1, final_prev="2026-12-11"), of(2, maquina="NÃO-PROGRAMADAS"),
               of(3), of(4, final_real="2026-12-05"), of(5), of(6)])
    assert df["status_pedido"].tolist() == ["EM MQ - PREV - 11/12", "NÃO PROGRAMADA", "EM CARTEIRA", "EM CARTEIRA",
                                            "RESERVADO", "EM MQ - PREV - 10/12", "EM CARTEIRA"]
    assert df.at[1, "final_prev_of"] == pd.Timestamp("2026-12-11")
    assert pd.isna(df.at[7, "final_prev_of"])


def test_pedir_nova_data_so_para_quem_entrou_e_vai_atrasar():
    df = calc([ctlr(1, "2026-12-07", "2026-12-08", atraso="VAI ATRASAR"),
               ctlr(2, "2026-12-04", "2026-12-08", atraso="ATRASADO"),
               ctlr(3, "2026-12-03", "2026-12-08", atraso="VAI ATRASAR"),
               ctlr(4, "2026-12-07", "2026-12-08", atraso="OK")])
    assert df["alerta_24h"].fillna("").tolist() == [PEDIR_NOVA_DATA, PEDIR_NOVA_DATA, "", ""]


def test_pedidos_do_dia_sem_estoque():
    df = calc([ctlr(1, "2026-12-07", "2026-12-20"), ctlr(2, "2026-12-07", "2026-12-20"),
               ctlr(3, "2026-12-07", "2026-12-20"), ctlr(4, "2026-12-07", "2026-12-20", status="RESERVADO"),
               ctlr(5, "2026-12-01", "2026-12-20")]).reset_index()
    reserva = pd.DataFrame([
        {"num_pedido": 1, "prog": 1, "tem_estoque": "SIM", "motivo_sem_estoque": None},
        {"num_pedido": 2, "prog": 1, "tem_estoque": "SIM", "motivo_sem_estoque": None},
        {"num_pedido": 2, "prog": 1, "tem_estoque": "NÃO", "motivo_sem_estoque": "sem estoque elegível"},
        {"num_pedido": 5, "prog": 1, "tem_estoque": "NÃO", "motivo_sem_estoque": "x"}])
    sem = pedidos_do_dia(df, reserva)["sem_estoque"].set_index("num_ped")
    assert sem["motivo_estoque"].to_dict() == {2: "sem estoque elegível", 3: FORA_DA_CARTEIRA}
    assert pedidos_do_dia(df, None)["sem_estoque"].empty


def test_media_venda():
    base = dict(id_cli=10, id_prod=99, nome_cli="CLIENTE A", grupo_cli="G", gestor="ANA", uf="SP", desc_tecnica="SKU",
                categoria="MANUAL", operacao="VENDA", tipo_pedido="NORMAL")
    linhas = [
        {**base, "num_ped": 1, "dt_emissao": pd.Timestamp("2026-10-05"), "embarque": pd.Timestamp("2026-10-10"),
         "peso_entrega": 600, "status_pedido": "PEDIDO PRONTO"},
        {**base, "num_ped": 2, "dt_emissao": pd.Timestamp("2026-11-05"), "embarque": pd.Timestamp("2026-12-10"),
         "peso_entrega": 300, "status_pedido": "PEDIDO PRONTO"},
        {**base, "num_ped": 3, "dt_emissao": pd.Timestamp("2026-12-02"), "embarque": pd.Timestamp("2026-12-15"),
         "peso_entrega": 200, "status_pedido": "EM CARTEIRA"},
        {**base, "num_ped": 4, "dt_emissao": pd.Timestamp("2026-11-06"), "embarque": pd.Timestamp("2026-11-10"),
         "peso_entrega": 999, "status_pedido": "CANCELADO"},
        {**base, "num_ped": 5, "dt_emissao": pd.Timestamp("2026-11-07"), "embarque": pd.Timestamp("2026-11-10"),
         "peso_entrega": 999, "status_pedido": "PEDIDO PRONTO", "operacao": "BONIFICAÇÃO"},
    ]
    t, info = media_venda(pd.DataFrame(linhas), meses=3, hoje="2026-12-08")
    r = t.iloc[0]
    assert len(t) == 1 and info["inicio"] == pd.Timestamp("2026-09-01")
    assert r["Kg no período"] == 900 and r["Média kg/mês"] == 300 and r["Meses com pedido"] == 2
    assert r["Pedidos no período"] == 2 and r["Média kg/pedido"] == 450
    assert r["Kg mês atual"] == 200 and r["Kg em aberto"] == 200
    assert r["Último pedido"] == pd.Timestamp("2026-12-02")
    assert list(t.columns[-3:]) == ["kg set/26", "kg out/26", "kg nov/26"]
    # pela data de embarque o pedido 2 vai para o mês atual
    t2, _ = media_venda(pd.DataFrame(linhas), meses=3, por_embarque=True, hoje="2026-12-08")
    assert t2.iloc[0]["Kg no período"] == 600 and t2.iloc[0]["Kg mês atual"] == 500


# ===================================================================== rev011

from core.regras.AnalisePedidos import (ACIMA_DA_MEDIA, COLOCAR_NA_MAQUINA, COM_ATRASO, EM_ABERTO,  # noqa: E402
                                        EM_MAQUINA_ATRASA, NO_PRAZO, PROGRAMAR, ATRASADO_ABERTO, aviso_feriados,
                                        carteira_sem_estoque, historico_lead, historico_otd, indicadores_lead,
                                        indicadores_otd)


def test_dias_de_atraso_e_ordem_do_vai_atrasar():
    df = calc([ctlr(1, "2026-12-01", "2026-12-12", atraso="VAI ATRASAR"),      # OTD 10/12, OF 15/12 -> 5
               ctlr(2, "2026-12-01", "2026-12-12", atraso="VAI ATRASAR"),      # OF 11/12 -> 1
               ctlr(3, "2026-12-01", "2026-12-06", atraso="ATRASADO"),         # OTD 04/12, OF 05/12, hoje 07 -> 3
               ctlr(4, "2026-12-01", "2026-12-20")],
              [of(1, final_prev="2026-12-15"), of(2, final_prev="2026-12-11"), of(3, final_prev="2026-12-05"),
               of(4, final_prev="2026-12-10")])
    assert df["dias_atraso_otd"].tolist()[:3] == [5, 1, 3] and pd.isna(df.at[4, "dias_atraso_otd"])
    vai = pedidos_do_dia(df.reset_index())["vai_atrasar"]
    assert vai["num_ped"].tolist() == [1, 2]


def test_tratados_saem_da_lista_pedir_nova_data():
    df = calc([ctlr(1, "2026-12-07", "2026-12-08", atraso="VAI ATRASAR"),
               ctlr(2, "2026-12-07", "2026-12-08", atraso="VAI ATRASAR")]).reset_index()
    l = pedidos_do_dia(df, None, frozenset({"2|1"}))
    assert l["pedir_nova_data"]["num_ped"].tolist() == [1]
    assert l["pedir_nova_data_tratados"]["num_ped"].tolist() == [2]


def test_lead_time_mostra_estoque():
    df = calc([ctlr(1, "2026-12-07", "2026-12-08"), ctlr(2, "2026-12-07", "2026-12-08"),
               ctlr(3, "2026-12-07", "2026-12-08", status="RESERVADO")]).reset_index()
    reserva = pd.DataFrame([{"num_pedido": 1, "prog": 1, "tem_estoque": "SIM", "motivo_sem_estoque": None},
                            {"num_pedido": 2, "prog": 1, "tem_estoque": "NÃO", "motivo_sem_estoque": "sem pallet"}])
    lead = pedidos_do_dia(df, reserva)["lead_time"].set_index("num_ped")["estoque"].to_dict()
    assert lead == {1: "TEM ESTOQUE", 2: "sem pallet", 3: "RESERVADO"}


def test_carteira_sem_estoque_acao():
    df = calc([ctlr(1, "2026-11-01", "2026-12-20"),                          # sem OF -> colocar na máquina
               ctlr(2, "2026-11-01", "2026-12-20"),                          # não programada
               ctlr(3, "2026-11-01", "2026-12-12", atraso="VAI ATRASAR"),    # em máquina, atrasa
               ctlr(4, "2026-11-01", "2026-12-20"),                          # tem estoque: fora
               ctlr(5, "2026-11-01", "2026-12-20", status="RESERVADO")],     # já reservado: fora
              [of(2, maquina="NÃO-PROGRAMADAS"), of(3, final_prev="2026-12-15")]).reset_index()
    reserva = pd.DataFrame([{"num_pedido": n, "prog": 1, "tem_estoque": "NÃO" if n != 4 else "SIM",
                             "motivo_sem_estoque": "sem estoque elegível"} for n in (1, 2, 3, 4, 5)])
    t = carteira_sem_estoque(df, reserva, "2026-12-07").set_index("num_ped")
    assert t["acao"].to_dict() == {1: COLOCAR_NA_MAQUINA, 2: PROGRAMAR, 3: EM_MAQUINA_ATRASA}
    assert t.at[3, "dias_ate_otd"] == 3
    assert carteira_sem_estoque(df, None).empty


def test_historico_otd_uma_vez_atrasado_fica_atrasado():
    base = dict(nome_cli="C", desc_tecnica="P", categoria="MANUAL", uf="SP", peso_prod=0)
    dia1 = calc([ctlr(1, "2026-12-01", "2026-12-07", atraso="ATRASADO", **base),   # OTD 05/12
                 ctlr(2, "2026-12-01", "2026-12-07", **base),
                 ctlr(3, "2026-12-01", "2026-12-20", **base),                        # OTD ainda não chegou
                 ctlr(4, "2026-11-01", "2026-11-26", **base)]).reset_index()         # OTD 24/11: fora dos 7 dias
    h = historico_otd(None, dia1, "2026-12-07").set_index("num_ped")
    assert h["resultado"].to_dict() == {1: COM_ATRASO, 2: NO_PRAZO}
    dia2 = dia1.assign(atraso_otd="OK")
    h2 = historico_otd(h.reset_index(), dia2, "2026-12-08").set_index("num_ped")
    assert h2.at[1, "resultado"] == COM_ATRASO
    t = indicadores_otd(h2.reset_index(), "mes")
    assert t.iloc[-1]["Pedidos"] == 2 and t.iloc[-1]["% no prazo"] == 50


def test_historico_lead_acompanha_ate_sair():
    base = dict(nome_cli="C", desc_tecnica="P", categoria="MANUAL", uf="SP")
    d1 = calc([ctlr(1, "2026-12-04", "2026-12-07", **base), ctlr(2, "2026-12-04", "2026-12-07", **base),
               ctlr(3, "2026-12-04", "2026-12-07", **base)], hoje="2026-12-04").reset_index()
    h = historico_lead(None, d1, "2026-12-04")
    assert set(h["resultado"]) == {EM_ABERTO}
    d2 = d1.copy()
    d2["status_pedido"] = ["PEDIDO PRONTO", "PEDIDO PRONTO", "EM CARTEIRA"]
    d2["lead_time"] = None
    d2["dt_romaneio"] = [pd.Timestamp("2026-12-07"), pd.Timestamp("2026-12-09"), pd.NaT]
    h2 = historico_lead(h, d2, "2026-12-09").set_index("num_ped")
    assert h2["resultado"].to_dict() == {1: NO_PRAZO, 2: COM_ATRASO, 3: ATRASADO_ABERTO}
    t = indicadores_lead(h2.reset_index())
    assert t.iloc[-1]["Pedidos"] == 3 and t.iloc[-1]["No prazo"] == 1


def test_media_venda_alerta_e_frequencia():
    base = dict(id_cli=10, id_prod=99, nome_cli="A", grupo_cli="G", gestor="X", uf="SP", desc_tecnica="SKU",
                categoria="MANUAL", operacao="VENDA", tipo_pedido="NORMAL", status_pedido="PEDIDO PRONTO")
    linhas = [{**base, "num_ped": i, "dt_emissao": pd.Timestamp(f"2026-{m:02d}-05"), "embarque": pd.Timestamp(f"2026-{m:02d}-10"),
               "peso_entrega": 100} for i, m in enumerate(range(6, 12), start=1)]
    linhas.append({**base, "num_ped": 99, "dt_emissao": pd.Timestamp("2026-12-02"), "embarque": pd.Timestamp("2026-12-20"),
                   "peso_entrega": 400, "status_pedido": "EM CARTEIRA"})
    t, _ = media_venda(pd.DataFrame(linhas), meses=6, hoje="2026-12-08")
    r = t.iloc[0]
    assert r["Frequência"] == "TODO MÊS" and r["Alerta carteira"] == ACIMA_DA_MEDIA and r["Tendência %"] == 0


def test_aviso_feriados():
    assert aviso_feriados(("2026-12-25",), "2026-06-01") == ""
    assert "2027" in aviso_feriados(("2026-12-25",), "2026-12-08")
