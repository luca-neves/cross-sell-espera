"""Tese de cross-sell com dado real de mercado (Instacart, 3,3 milhões de pedidos com itens, 2017).

Pergunta: quanto da demanda escapa do pedido e volta num segundo pedido logo depois, e dava para
prever o que oferecer enquanto o primeiro pedido ainda não chegou (jornada "waiting")?

  1. volta rápida   -> pedido seguinte em até 1 dia (days_since_prior_order <= 1)
  2. esquecido      -> corredor que está na volta e não estava no pedido anterior
  3. previsível     -> esquecido que o cliente já tinha comprado 2+ vezes antes: dava para oferecer
  4. 80/20          -> quantos corredores concentram 80% do esquecido previsível; leitura por departamento
  5. segmento       -> frequência e tempo de casa do cliente: onde a volta rápida se concentra
  6. backtest       -> recomendador "top 3 corredores habituais fora do carrinho" contra o mais vendido
  7. home pós-pedido-> ciclo de recompra por departamento (quando lembrar na home)

Corredor (aisle, 134) é o nível de oferta: produto exato erra marca e tamanho; departamento (21) é largo demais.
Uso: uv run python analises/tese_instacart.py   (cria dados/instacart.duckdb e grava saida/tese.json)
"""
import json
import time
from pathlib import Path

import duckdb
import yaml

RAIZ = Path(__file__).resolve().parents[1]
BRUTOS = (RAIZ / "dados" / "brutos").as_posix()
BANCO = RAIZ / "dados" / "instacart.duckdb"
SAIDA = RAIZ / "saida" / "tese.json"
JANELA_VOLTA_DIAS = 1
MIN_COMPRAS_PREVISIVEL = 2
TOP_K = 3
# a exclusão de oferta vem do playbook: o número publicado é o da regra que vai para produção
EXCLUIR = yaml.safe_load((RAIZ / "playbooks" / "cross-sell-espera.yaml").read_text(encoding="utf-8"))["oferta"]["excluir_departamentos"]


def montar_base(con: duckdb.DuckDBPyConnection) -> dict:
    """Carrega, valida e separa rejeitados. Pedido de teste (sem itens) fica fora."""
    con.execute(f"""
        create or replace table pedidos_brutos as select * from read_csv('{BRUTOS}/orders.csv');
        create or replace table itens_brutos as
            select * from read_csv('{BRUTOS}/order_products__prior.csv')
            union all select * from read_csv('{BRUTOS}/order_products__train.csv');
        create or replace table produtos as
            select p.product_id, p.product_name, p.aisle_id, a.aisle, p.department_id, d.department
            from read_csv('{BRUTOS}/products.csv') p
            join read_csv('{BRUTOS}/aisles.csv') a using (aisle_id)
            join read_csv('{BRUTOS}/departments.csv') d using (department_id);

        create or replace temp table pedidos0 as
            select order_id, user_id, order_number, order_dow,
                   cast(order_hour_of_day as int) as hora, days_since_prior_order as dias
            from pedidos_brutos
            where eval_set in ('prior', 'train')
              and (order_number = 1) = (days_since_prior_order is null)   -- só o 1º pedido não tem intervalo
              and coalesce(days_since_prior_order, 0) between 0 and 30;
        create or replace table pedidos as
            select *, sum(coalesce(dias, 0)) over (partition by user_id order by order_number) as dia_acumulado
            from pedidos0;

        create or replace table itens as
            select distinct i.order_id, i.product_id
            from itens_brutos i
            semi join pedidos using (order_id)
            semi join produtos using (product_id);

        -- um registro por cliente x pedido x corredor: o nível em que a oferta acontece
        create or replace temp table corredor_pedido0 as
            select p.user_id, p.order_number, pr.aisle_id, any_value(pr.aisle) as aisle,
                   any_value(pr.department) as department, count(*) as itens
            from itens i join pedidos p using (order_id) join produtos pr using (product_id)
            group by all;
        create or replace table corredor_pedido as
            select *, row_number() over (partition by user_id, aisle_id order by order_number) - 1 as vezes_antes
            from corredor_pedido0;
    """)
    q = lambda sql: con.sql(sql).fetchone()[0]  # noqa: E731
    return {
        "pedidos_brutos_com_itens": q("select count(*) from pedidos_brutos where eval_set in ('prior','train')"),
        "pedidos_validos": q("select count(*) from pedidos"),
        "itens_brutos": q("select count(*) from itens_brutos"),
        "itens_validos": q("select count(*) from itens"),
        "itens_rejeitados_produto_desconhecido": q("select count(*) from itens_brutos anti join produtos using (product_id)"),
        "itens_duplicados": q("select count(*) - count(distinct (order_id, product_id)) from itens_brutos"),
        "clientes": q("select count(distinct user_id) from pedidos"),
        "corredores": q("select count(*) from (select distinct aisle_id from corredor_pedido)"),
        "linhas_cliente_pedido_corredor": q("select count(*) from corredor_pedido"),
    }


def voltas_rapidas(con) -> dict:
    con.execute(f"""
        create or replace table pares as
            select p.user_id, p.order_number as pedido, q.order_number as volta, q.dias,
                   q.dias <= {JANELA_VOLTA_DIAS} as rapida
            from pedidos p join pedidos q on q.user_id = p.user_id and q.order_number = p.order_number + 1;

        create or replace table esquecidos as
            select r.user_id, r.pedido, r.volta, c.aisle_id, c.aisle, c.department, c.itens,
                   c.vezes_antes >= {MIN_COMPRAS_PREVISIVEL} as previsivel
            from pares r
            join corredor_pedido c on c.user_id = r.user_id and c.order_number = r.volta
            where r.rapida
              and not exists (select 1 from corredor_pedido a
                              where a.user_id = r.user_id and a.order_number = r.pedido and a.aisle_id = c.aisle_id);
    """)
    geral = con.sql("""
        select count(*) as pares, count(*) filter (rapida) as voltas_rapidas,
               avg(rapida::int) as taxa_volta_rapida,
               count(*) filter (dias = 0) as voltas_mesmo_dia
        from pares""").fetchone()
    por_volta = con.sql("""
        select count(*) as voltas,
               avg((esq > 0)::int) as com_esquecido,
               avg((prev > 0)::int) as com_previsivel,
               avg(esq) as corredores_esquecidos_por_volta,
               sum(prev)::double / nullif(sum(esq), 0) as fracao_previsivel
        from (select r.user_id, r.pedido,
                     count(e.aisle_id) as esq, count(e.aisle_id) filter (e.previsivel) as prev
              from pares r left join esquecidos e using (user_id, pedido)
              where r.rapida group by all)""").fetchone()
    return {
        "pares_pedido_seguinte": geral[0], "voltas_rapidas": geral[1], "taxa_volta_rapida": geral[2],
        "voltas_mesmo_dia": geral[3], "voltas_com_corredor_novo": por_volta[1],
        "voltas_com_esquecido_previsivel": por_volta[2], "corredores_novos_por_volta": por_volta[3],
        "fracao_esquecido_previsivel": por_volta[4],
    }


def concentracao(con) -> dict:
    corredores = con.sql("""
        select aisle, department, count(*) as ocorrencias, sum(itens) as itens
        from esquecidos where previsivel group by all order by ocorrencias desc""").df()
    corredores["acumulado"] = corredores.ocorrencias.cumsum() / corredores.ocorrencias.sum()
    n80 = int((corredores.acumulado < 0.8).sum()) + 1
    departamentos = con.sql("""
        with esq as (select department, count(*) as esquecido_previsivel from esquecidos where previsivel group by 1),
             base as (select c.department, count(*) as presenca_em_pedidos
                      from corredor_pedido c group by 1)
        select b.department, coalesce(e.esquecido_previsivel, 0) as esquecido_previsivel,
               b.presenca_em_pedidos,
               coalesce(e.esquecido_previsivel, 0) / sum(coalesce(e.esquecido_previsivel, 0)) over () as fatia_esquecido,
               b.presenca_em_pedidos / sum(b.presenca_em_pedidos) over () as fatia_presenca
        from base b left join esq e using (department)
        order by esquecido_previsivel desc""").df()
    departamentos["indice_esquecimento"] = departamentos.fatia_esquecido / departamentos.fatia_presenca
    return {
        "corredores_com_esquecido": len(corredores), "corredores_para_80pct": n80,
        "top_corredores": corredores.head(15).to_dict("records"),
        "departamentos": departamentos.to_dict("records"),
    }


def segmentos(con) -> list[dict]:
    """Segmento pelo comportamento ATÉ o pedido (sem olhar o futuro): tempo de casa e ritmo.
    A fatia de cada segmento no esquecido previsível é a conta do 80/20 da elegibilidade."""
    df = _segmentos(con)
    volta_prev = df.pedidos * df.taxa_volta_com_previsivel
    df["fatia_pedidos"] = df.pedidos / df.pedidos.sum()
    df["fatia_volta_previsivel"] = volta_prev / volta_prev.sum()
    return df.to_dict("records")


ELEGIVEL_SQL = "pedido >= 4 and ritmo_medio <= 7"  # o mesmo critério do playbook (conferido em testes)


def elegiveis_e_cuped(con) -> dict:
    """Linha de base do teste da espera entre os elegíveis e o ganho previsto de CUPED.

    Métrica primária do desenho: cliente com pedido extra em até 1 dia (volta rápida). Covariável
    pré-teste: a taxa de volta rápida do próprio cliente nos pedidos anteriores. A variância que ela
    remove (correlação²) é a fração de amostra economizada."""
    con.execute(f"""
        create or replace table pares_seg as
            select r.*, p.dia_acumulado / nullif(r.pedido - 1, 0) as ritmo_medio,
                   coalesce(avg(r.rapida::int) over (partition by r.user_id order by r.pedido
                            rows between unbounded preceding and 1 preceding), 0) as taxa_volta_antes
            from pares r join pedidos p on p.user_id = r.user_id and p.order_number = r.pedido;
    """)
    linha = con.execute(f"""
        select count(*) filter ({ELEGIVEL_SQL}), count(*),
               avg(rapida::int) filter ({ELEGIVEL_SQL}),
               corr(rapida::int, taxa_volta_antes) filter ({ELEGIVEL_SQL}),
               count(distinct user_id) filter ({ELEGIVEL_SQL})
        from pares_seg""").fetchone()
    return {"criterio": ELEGIVEL_SQL, "pedidos_elegiveis": linha[0], "fracao_pedidos_elegiveis": linha[0] / linha[1],
            "clientes_elegiveis": linha[4], "taxa_volta_rapida_elegiveis": linha[2],
            "correlacao_covariavel": linha[3], "reducao_variancia_cuped": linha[3] ** 2}


def _segmentos(con):
    return con.sql(f"""
        with base as (
            select r.*, p.dia_acumulado,
                   case when r.pedido < 4 then '1) 1–3 pedidos'
                        when r.pedido < 11 then '2) 4–10 pedidos'
                        when r.pedido < 31 then '3) 11–30 pedidos'
                        else '4) 31+ pedidos' end as tempo_de_casa,
                   case when r.pedido = 1 then '0) sem histórico'
                        when p.dia_acumulado / (r.pedido - 1) <= 7 then '1) semanal (≤7 dias)'
                        when p.dia_acumulado / (r.pedido - 1) <= 15 then '2) quinzenal (8–15)'
                        else '3) mensal (16+)' end as ritmo
            from pares r join pedidos p on p.user_id = r.user_id and p.order_number = r.pedido),
        prev as (select user_id, pedido, count(*) as n from esquecidos where previsivel group by all)
        select tempo_de_casa, ritmo, count(*) as pedidos,
               avg(rapida::int) as taxa_volta_rapida,
               avg((rapida and coalesce(prev.n, 0) > 0)::int) as taxa_volta_com_previsivel
        from base left join prev using (user_id, pedido)
        group by all order by 1, 2""").df()


def backtest(con) -> dict:
    """Recomendador da espera, avaliado no que o cliente comprou de verdade na volta rápida.

    No pedido k (com 3+ pedidos de histórico), oferece os TOP_K corredores mais frequentes do cliente
    que NÃO estão no carrinho (desempate: o comprado mais recentemente). Linha de base: os TOP_K
    corredores mais vendidos da loja que não estão no carrinho. Acerto = o corredor aparece na volta.
    """
    excluidos = ", ".join(f"'{d}'" for d in EXCLUIR) or "''"
    con.execute(f"""
        create or replace table pares_bt as
            select user_id, pedido, volta, rapida, ({ELEGIVEL_SQL}) as elegivel
            from pares_seg where pedido >= 4 and (rapida or hash(user_id, pedido) % 20 = 0);
        create or replace table fora_da_oferta as
            select distinct aisle_id from produtos where department in ({excluidos});

        create or replace table candidatos as
            with hist as (
                select b.user_id, b.pedido, c.aisle_id,
                       count(*) as compras, max(c.order_number) as ultima
                from pares_bt b join corredor_pedido c on c.user_id = b.user_id and c.order_number < b.pedido
                group by all)
            select h.* from hist h
            where h.aisle_id not in (select aisle_id from fora_da_oferta)
              and not exists (select 1 from corredor_pedido a
                              where a.user_id = h.user_id and a.order_number = h.pedido and a.aisle_id = h.aisle_id)
            qualify row_number() over (partition by h.user_id, h.pedido order by compras desc, ultima desc, aisle_id) <= {TOP_K};

        create or replace table populares as
            select aisle_id, count(*) as pedidos from corredor_pedido
            where aisle_id not in (select aisle_id from fora_da_oferta) group by 1 order by 2 desc limit 30;
        create or replace table candidatos_pop as
            select b.user_id, b.pedido, p.aisle_id from pares_bt b cross join populares p
            where not exists (select 1 from corredor_pedido a
                              where a.user_id = b.user_id and a.order_number = b.pedido and a.aisle_id = p.aisle_id)
            qualify row_number() over (partition by b.user_id, b.pedido order by p.pedidos desc) <= {TOP_K};
    """)

    def medir(tabela: str) -> dict:
        linhas = con.sql(f"""
            with acertos as (
                select b.user_id, b.pedido, b.rapida, b.elegivel,
                       count(c.aisle_id) as ofertados,
                       count(v.aisle_id) as acertos
                from pares_bt b
                left join {tabela} c using (user_id, pedido)
                left join corredor_pedido v on v.user_id = b.user_id and v.order_number = b.volta and v.aisle_id = c.aisle_id
                group by all),
            novos as (select user_id, pedido, count(*) as novos from esquecidos group by all)
            select a.rapida, a.elegivel, count(*) as pares,
                   avg((a.acertos > 0)::int) as taxa_acerto_algum,
                   sum(a.acertos)::double / sum(a.ofertados) as precisao,
                   sum(a.acertos) filter (a.rapida)::double / nullif(sum(n.novos) filter (a.rapida), 0) as cobertura_do_esquecido
            from acertos a left join novos n using (user_id, pedido)
            group by 1, 2 order by 1 desc, 2 desc""").df()
        return {("volta_rapida" if r.rapida else "amostra_demais_pedidos") + ("_elegiveis" if r.elegivel else "_nao_elegiveis"): {
            "pares": int(r.pares), "taxa_acerto_algum": float(r.taxa_acerto_algum), "precisao": float(r.precisao),
            "cobertura_do_esquecido": None if r.cobertura_do_esquecido != r.cobertura_do_esquecido
            else float(r.cobertura_do_esquecido)} for r in linhas.itertuples()}

    return {"top_k": TOP_K, "excluidos": EXCLUIR, "personalizado": medir("candidatos"), "mais_vendidos": medir("candidatos_pop")}


def ciclo_recompra(con) -> list[dict]:
    """Dias entre duas compras seguidas do mesmo corredor pelo mesmo cliente, por departamento.
    O Instacart corta days_since_prior_order em 30: ciclo longo fica subestimado (dito no readout)."""
    return con.sql("""
        with seq as (
            select c.department, p.dia_acumulado
                   - lag(p.dia_acumulado) over (partition by c.user_id, c.aisle_id order by c.order_number) as intervalo
            from corredor_pedido c join pedidos p on p.user_id = c.user_id and p.order_number = c.order_number)
        select department, count(*) as recompras,
               quantile_cont(intervalo, 0.25) as p25, median(intervalo) as mediana, quantile_cont(intervalo, 0.75) as p75
        from seq where intervalo is not null group by 1 order by mediana, recompras desc""").df().to_dict("records")


def main() -> None:
    inicio = time.time()
    con = duckdb.connect(str(BANCO))
    con.execute("set memory_limit = '10GB'; set preserve_insertion_order = false")
    etapas = {}
    resultado = {"fonte": "Instacart Market Basket Analysis (2017), arquivos prior + train",
                 "janela_volta_dias": JANELA_VOLTA_DIAS, "min_compras_previsivel": MIN_COMPRAS_PREVISIVEL}
    for nome, funcao in [("base", montar_base), ("volta_rapida", voltas_rapidas), ("concentracao", concentracao),
                         ("segmentos", segmentos), ("elegiveis", elegiveis_e_cuped), ("backtest", backtest), ("ciclo_recompra", ciclo_recompra)]:
        t = time.time()
        resultado[nome] = funcao(con)
        etapas[nome] = round(time.time() - t, 1)
        print(f"  {nome}: {etapas[nome]} s")
    resultado["tempo_segundos"] = etapas
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps(resultado, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print(json.dumps({k: resultado[k] for k in ("base", "volta_rapida")}, ensure_ascii=False, indent=1, default=float))
    print(f"total {time.time() - inicio:.0f} s")


if __name__ == "__main__":
    main()
