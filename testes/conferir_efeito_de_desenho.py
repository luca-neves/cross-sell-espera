"""Confere o efeito de desenho do desenho_teste_espera.py por outro caminho: bootstrap por cliente.

Sorteia clientes com reposição, recalcula a taxa por pedido e compara a variância observada com a
ingênua (pedidos independentes). Uso: uv run python testes/conferir_efeito_de_desenho.py
Saída 0 se o bootstrap fica a menos de 10% do número do desenho.
"""
import json
import sys
from pathlib import Path

import duckdb
import numpy as np

RAIZ = Path(__file__).resolve().parents[1]


def main() -> int:
    con = duckdb.connect(str(RAIZ / "dados" / "instacart.duckdb"), read_only=True)
    por_cliente = con.sql("""
        with e as (
            select s.user_id, s.rapida::int as y, p.dia_acumulado,
                   min(p.dia_acumulado) over (partition by s.user_id) as inicio
            from pares_seg s join pedidos p on p.user_id = s.user_id and p.order_number = s.pedido
            where s.pedido >= 4 and s.ritmo_medio <= 7)
        select count(*) as n, sum(y) as s from e where dia_acumulado - inicio < 14 group by user_id""").df()
    n, s = por_cliente.n.to_numpy(), por_cliente.s.to_numpy()
    rng = np.random.default_rng(0)
    taxas = []
    for _ in range(1000):
        idx = rng.integers(0, len(n), len(n))
        taxas.append(s[idx].sum() / n[idx].sum())
    p = s.sum() / n.sum()
    deff_boot = np.var(taxas, ddof=1) / (p * (1 - p) / n.sum())
    deff_desenho = json.loads((RAIZ / "saida" / "desenho.json").read_text(encoding="utf-8"))["efeito_de_desenho"]["efeito_de_desenho"]
    print(f"efeito de desenho: bootstrap {deff_boot:.3f} · desenho {deff_desenho:.3f}")
    print(f"pedidos por cliente na janela: mediana {np.median(n):.0f}, p90 {np.percentile(n, 90):.0f}; "
          f"correlação entre nº de pedidos e taxa do cliente {np.corrcoef(n, s / n)[0, 1]:.2f}")
    return 0 if abs(deff_boot / deff_desenho - 1) < 0.10 else 1


if __name__ == "__main__":
    sys.exit(main())
