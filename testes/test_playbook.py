"""Playbook: o YAML valida, as regras recusam o que devem, e o motor Python dá exatamente o mesmo
resultado que o SQL da análise nos dados reais (caminho independente: se um dos dois mudar, o teste cai)."""
from pathlib import Path

import pytest

from cross_sell import playbook as pb

RAIZ = Path(__file__).resolve().parents[1]
ESPERA = RAIZ / "playbooks" / "cross-sell-espera.yaml"
BANCO = RAIZ / "dados" / "instacart.duckdb"


@pytest.fixture(scope="module")
def espera():
    return pb.carregar(ESPERA)


def test_todos_os_playbooks_validam():
    for arquivo in (RAIZ / "playbooks").glob("*.yaml"):
        assert pb.carregar(arquivo).elegibilidade


def test_regra_sem_porque_e_recusada():
    with pytest.raises(Exception):
        pb.Regra(campo="x", operador=">=", valor=1, porque="")


def test_elegivel_e_motivos_de_recusa(espera):
    ok, motivos = pb.avaliar(espera, {"pedidos_anteriores": 5, "ritmo_medio_dias": 6.5, "status_pedido": "em_separacao"})
    assert ok and motivos == []
    ok, motivos = pb.avaliar(espera, {"pedidos_anteriores": 2, "ritmo_medio_dias": 9, "status_pedido": "a_caminho"})
    assert not ok and len(motivos) == 3
    ok, motivos = pb.avaliar(espera, {"pedidos_anteriores": 5, "status_pedido": "confirmado"})
    assert not ok and motivos == ["sem dado: ritmo_medio_dias"]


def test_oferta_ordena_exclui_e_corta(espera):
    historico = {10: (5, 8, "dairy eggs"), 11: (5, 9, "produce"), 12: (7, 3, "snacks"),
                 13: (9, 9, "alcohol"), 14: (2, 9, "bakery"), 15: (6, 9, "frozen")}
    assert pb.ofertar(espera, historico, carrinho={15}) == [12, 11, 10]


precisa_do_banco = pytest.mark.skipif(not BANCO.exists(), reason="rode analises/tese_instacart.py antes")


@precisa_do_banco
def test_elegibilidade_do_motor_bate_com_o_sql_da_analise(espera):
    import duckdb
    con = duckdb.connect(str(BANCO), read_only=True)
    linhas = con.sql("""
        select pedido, ritmo_medio, (pedido >= 4 and ritmo_medio <= 7) as elegivel_sql
        from pares_seg using sample 300000 rows (reservoir, 7)""").fetchall()
    divergentes = 0
    for pedido, ritmo, elegivel_sql in linhas:
        ok, _ = pb.avaliar(espera, {"pedidos_anteriores": pedido - 1, "ritmo_medio_dias": ritmo,
                                    "status_pedido": "confirmado"})
        divergentes += ok != bool(elegivel_sql)
    assert divergentes == 0
    assert sum(1 for *_, e in linhas if e) > 50_000  # a amostra tem elegíveis de verdade


@precisa_do_banco
def test_oferta_do_motor_bate_com_o_backtest_sql(espera):
    import duckdb
    con = duckdb.connect(str(BANCO), read_only=True)
    pares = con.sql("select user_id, pedido from pares_bt using sample 3000 rows (reservoir, 11)").fetchall()
    valores = ",".join(f"({u},{p})" for u, p in pares)
    sql = {}
    for user_id, pedido, aisle_id in con.sql(f"""
            select c.user_id, c.pedido, c.aisle_id from candidatos c
            semi join (values {valores}) s(user_id, pedido) using (user_id, pedido)
            order by c.user_id, c.pedido, c.compras desc, c.ultima desc, c.aisle_id""").fetchall():
        sql.setdefault((user_id, pedido), []).append(aisle_id)
    usuarios = sorted({u for u, _ in pares})
    linhas = con.execute(f"""select user_id, order_number, aisle_id, department from corredor_pedido
                             where user_id in ({",".join(map(str, usuarios))})""").fetchall()
    por_usuario = {}
    for user_id, numero, aisle_id, departamento in linhas:
        por_usuario.setdefault(user_id, []).append((numero, aisle_id, departamento))
    for user_id, pedido in pares:
        historico, carrinho = {}, set()
        for numero, aisle_id, departamento in por_usuario[user_id]:
            if numero < pedido:
                compras, ultima, _ = historico.get(aisle_id, (0, 0, departamento))
                historico[aisle_id] = (compras + 1, max(ultima, numero), departamento)
            elif numero == pedido:
                carrinho.add(aisle_id)
        assert pb.ofertar(espera, historico, carrinho) == sql.get((user_id, pedido), []), (user_id, pedido)
