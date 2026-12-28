"""Desenho do teste A/B da espera: quantos pedidos, quantos dias, com e sem CUPED.

Entradas reais: linha de base e correlação da covariável (saida/tese.json) e o efeito de desenho do
sorteio por cliente, medido aqui no Instacart numa janela de 14 dias (a duração mínima do playbook).
Entrada que NÃO é dado: o tráfego de pedidos elegíveis por dia. Vai em cenários, marcado como premissa.

Uso: uv run python analises/desenho_teste_espera.py   (grava saida/desenho.json)
"""
import json
import sys
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from cross_sell import estatistica as est  # noqa: E402
from cross_sell import playbook as pb  # noqa: E402

SAIDA = RAIZ / "saida" / "desenho.json"
MDES = [0.05, 0.10, 0.15, 0.20]
TRAFEGO_CENARIOS = [5_000, 20_000, 100_000]  # pedidos elegíveis por dia: premissa, não dado


def efeito_de_desenho(janela_dias: int) -> dict:
    """Variância da taxa por pedido quando o sorteio é por cliente (agrupada por cliente) dividida
    pela variância ingênua (pedidos independentes). Multiplica o tamanho de amostra."""
    con = duckdb.connect(str(RAIZ / "dados" / "instacart.duckdb"), read_only=True)
    linha = con.execute(f"""
        with e as (
            select s.user_id, s.rapida::int as y, p.dia_acumulado,
                   min(p.dia_acumulado) over (partition by s.user_id) as inicio
            from pares_seg s join pedidos p on p.user_id = s.user_id and p.order_number = s.pedido
            where s.pedido >= 4 and s.ritmo_medio <= 7),
        janela as (select * from e where dia_acumulado - inicio < {janela_dias}),
        por_cliente as (select user_id, count(*) as n, sum(y) as s from janela group by 1),
        tot as (select sum(n) as n, sum(s) as s from por_cliente)
        select tot.n, tot.s / tot.n as p,
               sum(power(c.s - (tot.s / tot.n) * c.n, 2)) / power(tot.n, 2) as var_agrupada,
               count(*) as clientes
        from por_cliente c, tot group by tot.n, tot.s""").fetchone()
    n, p, var_agrupada, clientes = linha
    var_ingenua = p * (1 - p) / n
    return {"janela_dias": janela_dias, "pedidos": n, "clientes": clientes, "pedidos_por_cliente": n / clientes,
            "taxa_na_janela": p, "efeito_de_desenho": var_agrupada / var_ingenua}


def main() -> None:
    tese = json.loads((RAIZ / "saida" / "tese.json").read_text(encoding="utf-8"))
    playbook = pb.carregar(RAIZ / "playbooks" / "cross-sell-espera.yaml")
    d = playbook.desenho
    p_base = tese["elegiveis"]["taxa_volta_rapida_elegiveis"]
    reducao = tese["elegiveis"]["reducao_variancia_cuped"]
    deff = efeito_de_desenho(d.duracao_minima_dias)

    linhas = []
    for mde in MDES:
        # a primária deve CAIR: o efeito é p_base * (1 - mde); a fórmula é simétrica no sinal
        n_ingenuo = est.tamanho_amostra_proporcao(p_base, -mde, d.alfa, d.poder)
        n_cluster = int(n_ingenuo * deff["efeito_de_desenho"])
        n_cuped = int(n_cluster * (1 - reducao))
        linha = {"mde_relativo": mde, "efeito_absoluto_pp": p_base * mde * 100,
                 "pedidos_por_braco_ingenuo": n_ingenuo, "pedidos_por_braco_sorteio_por_cliente": n_cluster,
                 "pedidos_por_braco_com_cuped": n_cuped,
                 "dias_por_trafego": {str(t): est.duracao_dias(n_cuped, len(d.divisao), t) for t in TRAFEGO_CENARIOS}}
        linhas.append(linha)

    resultado = {"linha_de_base": p_base, "reducao_variancia_cuped": reducao, "alfa": d.alfa, "poder": d.poder,
                 "mde_do_playbook": d.mde_relativo, "efeito_de_desenho": deff,
                 "trafego_cenarios_premissa": TRAFEGO_CENARIOS, "tabela": linhas}
    SAIDA.write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"linha de base {p_base:.2%} · CUPED -{reducao:.1%} · efeito de desenho {deff['efeito_de_desenho']:.3f} "
          f"({deff['pedidos_por_cliente']:.2f} pedidos/cliente em {deff['janela_dias']} dias)")
    for l in linhas:
        print(f"  MDE {l['mde_relativo']:.0%} ({l['efeito_absoluto_pp']:.2f} p.p.): {l['pedidos_por_braco_ingenuo']:>7} → "
              f"{l['pedidos_por_braco_sorteio_por_cliente']:>7} → {l['pedidos_por_braco_com_cuped']:>7} por braço · dias {l['dias_por_trafego']}")


if __name__ == "__main__":
    main()
