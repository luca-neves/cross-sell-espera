"""Cada fórmula do motor conferida por outro caminho: statsmodels/scipy e simulação de Monte Carlo."""
import numpy as np
import pytest
from scipy import stats
from statsmodels.stats.proportion import (confint_proportions_2indep, proportions_ztest,
                                          samplesize_proportions_2indep_onetail)

from cross_sell import estatistica as e


def test_tamanho_amostra_bate_com_statsmodels():
    for p_base, mde in [(0.05, 0.10), (0.15, 0.05), (0.30, 0.03)]:
        nosso = e.tamanho_amostra_proporcao(p_base, mde)
        p2 = p_base * (1 + mde)
        deles = samplesize_proportions_2indep_onetail(p2 - p_base, p_base, 0.8, alpha=0.05,
                                                      alternative="two-sided")
        assert nosso == pytest.approx(deles, rel=0.02)


def test_mde_inverte_tamanho_amostra():
    n = e.tamanho_amostra_proporcao(0.08, 0.07)
    assert e.mde_relativo_por_amostra(0.08, n) == pytest.approx(0.07, rel=0.01)


def test_duracao_em_semanas_cheias():
    assert e.duracao_dias(10_000, 2, 1_000) == 21  # 20 dias -> 3 semanas
    assert e.duracao_dias(100, 2, 1_000) == 7       # nunca menos de uma semana


def test_proporcoes_p_e_ic_batem_com_statsmodels():
    r = e.comparar_proporcoes(480, 10_000, 560, 10_100, "conv")
    _, p_deles = proportions_ztest([560, 480], [10_100, 10_000])
    assert r.p == pytest.approx(p_deles, rel=1e-9)
    baixo, alto = confint_proportions_2indep(560, 10_100, 480, 10_000, method="wald", compare="diff")
    assert (r.ic_baixo, r.ic_alto) == pytest.approx((baixo, alto), rel=1e-9)


def test_medias_p_bate_com_welch_do_scipy():
    rng = np.random.default_rng(1)
    c, t = rng.exponential(10, 3000), rng.exponential(10.8, 3200)
    r = e.comparar_medias(c[:40], t[:35], "gasto")  # amostra pequena: o grau de liberdade pesa no IC
    welch = stats.ttest_ind(t[:35], c[:40], equal_var=False)
    assert r.p == pytest.approx(welch.pvalue, rel=1e-9)
    ic = welch.confidence_interval(0.95)
    assert (r.ic_baixo, r.ic_alto) == pytest.approx((ic.low, ic.high), rel=1e-9)


def test_cuped_remove_correlacao_ao_quadrado_e_nao_muda_o_efeito():
    rng = np.random.default_rng(2)
    n = 20_000
    x = rng.normal(100, 20, 2 * n)
    y = 0.5 * x + rng.normal(0, 10, 2 * n)
    y[n:] += 2.0  # efeito verdadeiro = 2
    r, info = e.comparar_medias_cuped(y[:n], y[n:], x[:n], x[n:], "y")
    rho2 = np.corrcoef(x, y)[0, 1] ** 2
    assert info["reducao_variancia"] == pytest.approx(rho2, abs=0.01)
    assert r.ic_baixo < 2.0 < r.ic_alto
    sem = e.comparar_medias(y[:n], y[n:], "y")
    assert (r.ic_alto - r.ic_baixo) < 0.75 * (sem.ic_alto - sem.ic_baixo)


def test_teste_aa_da_falso_positivo_perto_de_5_por_cento():
    rng = np.random.default_rng(3)
    n, p = 4_000, 0.10
    positivos = sum(
        e.comparar_proporcoes(rng.binomial(n, p), n, rng.binomial(n, p), n, "aa").p < 0.05
        for _ in range(3_000)
    )
    assert 0.040 <= positivos / 3_000 <= 0.060


def test_poder_simulado_bate_com_o_desenho():
    rng = np.random.default_rng(4)
    p, mde = 0.10, 0.10
    n = e.tamanho_amostra_proporcao(p, mde)
    detectados = sum(
        e.comparar_proporcoes(rng.binomial(n, p), n, rng.binomial(n, p * (1 + mde)), n, "pw").p < 0.05
        for _ in range(3_000)
    )
    assert 0.77 <= detectados / 3_000 <= 0.83


def test_cobertura_do_ic_do_lift_relativo():
    rng = np.random.default_rng(5)
    n, p, lift = 20_000, 0.08, 0.10
    cobriu = 0
    for _ in range(2_000):
        r = e.comparar_proporcoes(rng.binomial(n, p), n, rng.binomial(n, p * (1 + lift)), n, "c")
        cobriu += r.lift_ic_baixo <= lift <= r.lift_ic_alto
    assert 0.93 <= cobriu / 2_000 <= 0.97


def test_srm():
    assert e.teste_srm([10_000, 10_150], [0.5, 0.5])["ok"]
    srm = e.teste_srm([10_000, 10_300], [0.5, 0.5])  # p ~ 0,035: ruído com amostra grande, não é SRM
    assert 0.001 < srm["p"] < 0.05 and srm["ok"]
    assert not e.teste_srm([10_000, 10_600], [0.5, 0.5])["ok"]


def test_holm_mais_conservador_que_bh():
    ps = [0.01, 0.02, 0.03, 0.04]
    assert all(h >= b for h, b in zip(e.corrigir_multiplos(ps, "holm"), e.corrigir_multiplos(ps, "fdr_bh")))


def _r(dif, baixo, alto, p, nome="m"):
    return e.Resultado(nome, 0.1, 0.1 + dif, dif, baixo, alto, 0, 0, 0, p, 100, 100)


@pytest.mark.parametrize("primaria,guard,srm,esperado", [
    (_r(0.01, 0.005, 0.015, 0.001), [], True, "escalar"),
    (_r(0.01, 0.005, 0.015, 0.001), [_r(-0.02, -0.03, -0.01, 0.001, "cancelamento")], True, "encerrar"),
    (_r(-0.01, -0.015, -0.005, 0.001), [], True, "encerrar"),
    (_r(0.001, -0.001, 0.003, 0.4), [], True, "encerrar"),   # IC todo abaixo do MDE de 0,005
    (_r(0.002, -0.004, 0.008, 0.5), [], True, "iterar"),
    (_r(0.01, 0.005, 0.015, 0.001), [], False, "invalidar"),
])
def test_regra_de_decisao(primaria, guard, srm, esperado):
    assert e.decidir(primaria, 0.005, guard, srm)["decisao"] == esperado
