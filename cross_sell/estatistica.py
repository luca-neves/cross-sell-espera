"""Motor de experimento: desenho, checagens, análise e regra de decisão de um teste A/B.

Fórmulas escritas à mão para ficarem legíveis; os testes conferem cada uma contra o
statsmodels/scipy (caminho independente) e por simulação (taxa de falso positivo e poder).
"""
from dataclasses import asdict, dataclass

import numpy as np
from scipy import stats
from statsmodels.stats.multitest import multipletests


def _z(alfa: float, bilateral: bool = True) -> float:
    return stats.norm.ppf(1 - alfa / 2) if bilateral else stats.norm.ppf(1 - alfa)


# ---------------------------------------------------------------- desenho

def tamanho_amostra_proporcao(p_base: float, mde_relativo: float, alfa: float = 0.05,
                              poder: float = 0.8) -> int:
    """Clientes por braço para detectar p_base -> p_base*(1+mde_relativo), teste bilateral.

    Usa a variância de cada braço (não a combinada): é a fórmula que o statsmodels usa com
    effect size de Cohen h só aproximadamente, então os testes aceitam 2% de diferença.
    """
    p1 = p_base
    p2 = p_base * (1 + mde_relativo)
    variancia = p1 * (1 - p1) + p2 * (1 - p2)
    n = (_z(alfa) + stats.norm.ppf(poder)) ** 2 * variancia / (p2 - p1) ** 2
    return int(np.ceil(n))


def mde_relativo_por_amostra(p_base: float, n_por_braco: int, alfa: float = 0.05,
                             poder: float = 0.8) -> float:
    """Menor lift relativo detectável com n por braço (inverte a função acima por bissecção)."""
    baixo, alto = 1e-4, 10.0
    for _ in range(80):
        meio = (baixo + alto) / 2
        if tamanho_amostra_proporcao(p_base, meio, alfa, poder) > n_por_braco:
            baixo = meio
        else:
            alto = meio
    return alto


def duracao_dias(n_por_braco: int, braços: int, elegiveis_por_dia: int, fracao_no_teste: float = 1.0) -> int:
    """Dias para juntar a amostra; arredonda para semanas cheias porque compra tem ciclo semanal."""
    dias = np.ceil(n_por_braco * braços / (elegiveis_por_dia * fracao_no_teste))
    return int(max(7, np.ceil(dias / 7) * 7))


# ---------------------------------------------------------------- checagens

def teste_srm(observados: list[int], proporcoes_esperadas: list[float]) -> dict:
    """Sample ratio mismatch: a divisão de tráfego saiu como planejada?

    p < 0,001 é o corte usual: com milhões de clientes, 0,05 dispararia por ruído e o teste
    seria descartado à toa. SRM invalida a leitura inteira (atribuição ou log quebrado).
    """
    obs = np.asarray(observados, dtype=float)
    esperados = obs.sum() * np.asarray(proporcoes_esperadas, dtype=float)
    qui2, p = stats.chisquare(obs, esperados)
    return {"qui2": float(qui2), "p": float(p), "ok": bool(p >= 0.001),
            "observados": [int(v) for v in observados], "esperados": esperados.round(1).tolist()}


# ---------------------------------------------------------------- análise

@dataclass
class Resultado:
    metrica: str
    controle: float
    tratamento: float
    diferenca: float
    ic_baixo: float
    ic_alto: float
    lift_relativo: float
    lift_ic_baixo: float
    lift_ic_alto: float
    p: float
    n_controle: int
    n_tratamento: int

    def dict(self) -> dict:
        return {k: (float(v) if isinstance(v, (float, np.floating)) else v) for k, v in asdict(self).items()}


def comparar_proporcoes(sucessos_c: int, n_c: int, sucessos_t: int, n_t: int, metrica: str,
                        alfa: float = 0.05) -> Resultado:
    """Diferença de proporções: p-valor pelo z com variância combinada (H0: iguais) e IC pela
    variância de cada braço (Wald). Lift relativo com IC pelo método delta no log da razão."""
    pc, pt = sucessos_c / n_c, sucessos_t / n_t
    p_comb = (sucessos_c + sucessos_t) / (n_c + n_t)
    ep_h0 = np.sqrt(p_comb * (1 - p_comb) * (1 / n_c + 1 / n_t))
    p = 2 * stats.norm.sf(abs(pt - pc) / ep_h0)
    ep = np.sqrt(pc * (1 - pc) / n_c + pt * (1 - pt) / n_t)
    z = _z(alfa)
    ep_log = np.sqrt((1 - pt) / sucessos_t + (1 - pc) / sucessos_c)
    razao = pt / pc
    return Resultado(metrica, pc, pt, pt - pc, pt - pc - z * ep, pt - pc + z * ep,
                     razao - 1, razao * np.exp(-z * ep_log) - 1, razao * np.exp(z * ep_log) - 1,
                     float(p), n_c, n_t)


def comparar_medias(y_c: np.ndarray, y_t: np.ndarray, metrica: str, alfa: float = 0.05) -> Resultado:
    """Diferença de médias por Welch (variâncias diferentes, comum em gasto: muito zero e cauda longa).
    Lift relativo com IC pelo método delta (razão de médias)."""
    y_c, y_t = np.asarray(y_c, float), np.asarray(y_t, float)
    mc, mt = y_c.mean(), y_t.mean()
    vc, vt = y_c.var(ddof=1) / len(y_c), y_t.var(ddof=1) / len(y_t)
    ep = np.sqrt(vc + vt)
    gl = (vc + vt) ** 2 / (vc ** 2 / (len(y_c) - 1) + vt ** 2 / (len(y_t) - 1))
    t = stats.t.ppf(1 - alfa / 2, gl)
    p = 2 * stats.t.sf(abs(mt - mc) / ep, gl)
    razao = mt / mc
    ep_razao = razao * np.sqrt(vt / mt ** 2 + vc / mc ** 2)
    z = _z(alfa)
    return Resultado(metrica, mc, mt, mt - mc, mt - mc - t * ep, mt - mc + t * ep,
                     razao - 1, razao - 1 - z * ep_razao, razao - 1 + z * ep_razao,
                     float(p), len(y_c), len(y_t))


def ajuste_cuped(y: np.ndarray, x: np.ndarray) -> tuple[np.ndarray, float, float]:
    """CUPED: tira de y a parte explicada por uma covariável de ANTES do teste (x).

    theta = cov(y, x) / var(x), estimado com os dois braços juntos (x é pré-teste, então não
    depende do tratamento e a média dos braços continua sem viés). Devolve y ajustado, theta e
    a fração de variância removida (= correlação²).
    """
    y, x = np.asarray(y, float), np.asarray(x, float)
    theta = np.cov(y, x, ddof=1)[0, 1] / x.var(ddof=1)
    y_aj = y - theta * (x - x.mean())
    reducao = 1 - y_aj.var(ddof=1) / y.var(ddof=1)
    return y_aj, float(theta), float(reducao)


def comparar_medias_cuped(y_c, y_t, x_c, x_t, metrica: str, alfa: float = 0.05) -> tuple[Resultado, dict]:
    y_c, y_t, x_c, x_t = (np.asarray(a, float) for a in (y_c, y_t, x_c, x_t))
    y_aj, theta, reducao = ajuste_cuped(np.concatenate([y_c, y_t]), np.concatenate([x_c, x_t]))
    r = comparar_medias(y_aj[: len(y_c)], y_aj[len(y_c):], metrica, alfa)
    # o lift relativo usa a média original do controle: o ajuste muda a variância, não o nível
    r.lift_relativo = r.diferenca / y_c.mean()
    r.lift_ic_baixo = r.ic_baixo / y_c.mean()
    r.lift_ic_alto = r.ic_alto / y_c.mean()
    r.controle, r.tratamento = y_c.mean(), y_c.mean() + r.diferenca
    return r, {"theta": theta, "reducao_variancia": reducao}


def corrigir_multiplos(pvalores: list[float], metodo: str = "holm") -> list[float]:
    """Vários recortes no mesmo teste inflam o falso positivo: Holm controla o erro da família
    inteira (mais conservador); 'fdr_bh' controla a fração de achados falsos (exploração)."""
    return multipletests(pvalores, method=metodo)[1].tolist()


# ---------------------------------------------------------------- decisão

def decidir(primaria: Resultado, mde_absoluto: float, guardrails: list[Resultado] | None = None,
            srm_ok: bool = True, alfa: float = 0.05) -> dict:
    """Regra de decisão combinada ANTES do teste (escrita no playbook), para ninguém escolher
    depois o recorte que deu certo.

    - SRM falhou            -> invalidar (não se lê o resultado)
    - guardrail piorou      -> encerrar, mesmo com a primária positiva
    - primária > 0 e p<alfa -> escalar
    - primária < 0 e p<alfa -> encerrar
    - IC inteiro abaixo do MDE -> encerrar (se houver efeito, é pequeno demais para valer o custo)
    - senão                 -> iterar (amostra curta ou efeito incerto: rodar mais ou mudar a variante)
    """
    if not srm_ok:
        return {"decisao": "invalidar", "motivo": "divisão de tráfego fora do planejado (SRM)"}
    piores = [g.metrica for g in (guardrails or []) if g.p < alfa and g.diferenca < 0]
    if piores:
        return {"decisao": "encerrar", "motivo": f"guardrail piorou: {', '.join(piores)}"}
    if primaria.p < alfa and primaria.diferenca > 0:
        return {"decisao": "escalar", "motivo": "efeito positivo e significativo na métrica primária"}
    if primaria.p < alfa and primaria.diferenca < 0:
        return {"decisao": "encerrar", "motivo": "efeito negativo e significativo na métrica primária"}
    if primaria.ic_alto < mde_absoluto:
        return {"decisao": "encerrar", "motivo": "IC inteiro abaixo do efeito mínimo que vale a pena"}
    return {"decisao": "iterar", "motivo": "efeito incerto: IC cruza zero e ainda comporta o MDE"}
