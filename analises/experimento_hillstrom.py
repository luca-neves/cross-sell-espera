"""Leitura completa de um teste A/B real: Hillstrom/MineThatData (2008), 64 mil clientes de um varejo
sorteados em 3 braços (e-mail de linha masculina, e-mail de linha feminina, sem e-mail).

É o mesmo roteiro que o playbook manda seguir em qualquer teste da jornada:
  1. validade  -> SRM e equilíbrio das variáveis de antes do teste
  2. efeito    -> primária (visita), secundárias (conversão, gasto), com Holm entre os braços
  3. precisão  -> CUPAC (CUPED com a previsão de um modelo como covariável)
  4. para quem -> efeito por segmento (com correção) e modelo de uplift (T-learner)
  5. regra     -> árvore rasa destila o uplift numa regra de elegibilidade legível, avaliada fora da amostra
  6. decisão   -> regra combinada antes (estatistica.decidir)

Uso: uv run python analises/experimento_hillstrom.py   (grava saida/experimento.json)
"""
import json
import sys
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field, ValidationError
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.model_selection import KFold, train_test_split
from sklearn.tree import DecisionTreeRegressor, export_text

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from cross_sell import estatistica as est  # noqa: E402

ENTRADA = RAIZ / "dados" / "brutos" / "hillstrom.csv"
SAIDA = RAIZ / "saida" / "experimento.json"
SEMENTE = 42
MDE_RELATIVO = 0.05  # o menor lift de visita que justificaria o custo do disparo (premissa do playbook)

PRE_TESTE = ["recency", "history", "mens", "womens", "newbie", "zip_code", "channel"]


class Linha(BaseModel):
    recency: int = Field(ge=1, le=12)
    history_segment: str
    history: float = Field(ge=0)
    mens: Literal[0, 1]
    womens: Literal[0, 1]
    zip_code: Literal["Surburban", "Urban", "Rural"]  # grafia original do arquivo
    newbie: Literal[0, 1]
    channel: Literal["Phone", "Web", "Multichannel"]
    segment: Literal["Mens E-Mail", "Womens E-Mail", "No E-Mail"]
    visit: Literal[0, 1]
    conversion: Literal[0, 1]
    spend: float = Field(ge=0)


def carregar() -> tuple[pd.DataFrame, int]:
    bruto = pd.read_csv(ENTRADA)
    validas, rejeitadas = [], 0
    for registro in bruto.to_dict("records"):
        try:
            validas.append(Linha(**registro).model_dump())
        except ValidationError:
            rejeitadas += 1
    df = pd.DataFrame(validas)
    # conversão sem visita ou gasto sem conversão seria log quebrado
    incoerente = ((df.conversion == 1) & (df.visit == 0)) | ((df.spend > 0) & (df.conversion == 0))
    rejeitadas += int(incoerente.sum())
    return df[~incoerente].reset_index(drop=True), rejeitadas


def matriz(df: pd.DataFrame) -> pd.DataFrame:
    x = df[PRE_TESTE].copy()
    for col in ["zip_code", "channel"]:
        x = pd.concat([x.drop(columns=col), pd.get_dummies(df[col], prefix=col, dtype=int)], axis=1)
    return x


def equilibrio(df: pd.DataFrame) -> list[dict]:
    """Diferença padronizada das variáveis de antes do teste entre cada braço e o controle.
    |d| < 0,1 é o corte usual: acima disso o sorteio desequilibrou o grupo."""
    x = matriz(df)
    controle = x[df.segment == "No E-Mail"]
    linhas = []
    for braco in ["Mens E-Mail", "Womens E-Mail"]:
        tratado = x[df.segment == braco]
        for col in x.columns:
            dp = np.sqrt((controle[col].var() + tratado[col].var()) / 2)
            d = 0.0 if dp == 0 else (tratado[col].mean() - controle[col].mean()) / dp
            linhas.append({"braco": braco, "variavel": col, "diferenca_padronizada": float(d)})
    return linhas


def previsao_fora_da_dobra(df: pd.DataFrame, alvo: str) -> np.ndarray:
    """Covariável do CUPAC: previsão do alvo feita só com variáveis de antes do teste, sem olhar o
    braço, e fora da dobra (o cliente nunca é previsto pelo modelo que o viu)."""
    x = matriz(df).to_numpy(float)
    y = df[alvo].to_numpy(float)
    prev = np.zeros(len(df))
    for treino, teste in KFold(5, shuffle=True, random_state=SEMENTE).split(x):
        modelo = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, random_state=SEMENTE)
        modelo.fit(x[treino], y[treino])
        prev[teste] = modelo.predict(x[teste])
    return prev


def efeitos(df: pd.DataFrame) -> dict:
    controle = df[df.segment == "No E-Mail"]
    saida = {"comparacoes": [], "cupac": []}
    cov = {alvo: previsao_fora_da_dobra(df, alvo) for alvo in ["visit", "spend"]}
    for braco in ["Mens E-Mail", "Womens E-Mail"]:
        trat = df[df.segment == braco]
        for metrica in ["visit", "conversion"]:
            r = est.comparar_proporcoes(int(controle[metrica].sum()), len(controle),
                                        int(trat[metrica].sum()), len(trat), metrica)
            saida["comparacoes"].append({"braco": braco, **r.dict()})
        r = est.comparar_medias(controle.spend, trat.spend, "spend")
        saida["comparacoes"].append({"braco": braco, **r.dict()})
        for alvo in ["visit", "spend"]:
            sem = est.comparar_medias(controle[alvo], trat[alvo], alvo)
            com, info = est.comparar_medias_cuped(controle[alvo], trat[alvo],
                                                  cov[alvo][controle.index], cov[alvo][trat.index], alvo)
            saida["cupac"].append({
                "braco": braco, "metrica": alvo, **info,
                "largura_ic_sem": sem.ic_alto - sem.ic_baixo, "largura_ic_com": com.ic_alto - com.ic_baixo,
                "diferenca_sem": sem.diferenca, "diferenca_com": com.diferenca,
                # amostra equivalente: menos variância = mesmo IC com menos clientes
                "economia_de_amostra": 1 - (com.ic_alto - com.ic_baixo) ** 2 / (sem.ic_alto - sem.ic_baixo) ** 2,
            })
    # dois braços contra o mesmo controle na mesma métrica: Holm por métrica
    for metrica in ["visit", "conversion", "spend"]:
        grupo = [c for c in saida["comparacoes"] if c["metrica"] == metrica]
        for c, p_aj in zip(grupo, est.corrigir_multiplos([c["p"] for c in grupo], "holm")):
            c["p_holm"] = p_aj
    return saida


def segmentos(df: pd.DataFrame, braco: str) -> list[dict]:
    """Efeito do braço na visita dentro de cada recorte, com Benjamini-Hochberg (exploração)."""
    df = df.assign(faixa_historico=pd.cut(df.history, [0, 100, 350, np.inf], right=False,
                                          labels=["até $100", "$100–350", "$350+"]),
                   comprou_masc=df.mens.map({1: "já comprou masc.", 0: "nunca comprou masc."}),
                   recencia=pd.cut(df.recency, [0, 3, 6, 12], labels=["1–3 meses", "4–6 meses", "7–12 meses"]),
                   cliente_novo=df.newbie.map({1: "novo (12 meses)", 0: "antigo"}))
    linhas = []
    for dimensao in ["comprou_masc", "faixa_historico", "recencia", "cliente_novo", "channel", "zip_code"]:
        for valor, parte in df.groupby(dimensao, observed=True):
            c, t = parte[parte.segment == "No E-Mail"], parte[parte.segment == braco]
            r = est.comparar_proporcoes(int(c.visit.sum()), len(c), int(t.visit.sum()), len(t), "visit")
            linhas.append({"dimensao": dimensao, "valor": str(valor), **r.dict()})
    for linha, p_aj in zip(linhas, est.corrigir_multiplos([l["p"] for l in linhas], "fdr_bh")):
        linha["p_bh"] = p_aj
    return linhas


def qini(uplift_previsto: np.ndarray, tratado: np.ndarray, y: np.ndarray, pontos: int = 20) -> list[dict]:
    """Curva Qini: ordenando do maior uplift previsto ao menor, quantas visitas incrementais se
    acumulam ao tratar os primeiros k% (visitas do tratado − visitas do controle reescaladas)."""
    ordem = np.argsort(-uplift_previsto)
    t, yy = tratado[ordem], y[ordem]
    curva = []
    for frac in np.linspace(0, 1, pontos + 1):
        k = int(round(frac * len(ordem)))
        nt, nc = t[:k].sum(), (1 - t[:k]).sum()
        yt, yc = (yy[:k] * t[:k]).sum(), (yy[:k] * (1 - t[:k])).sum()
        incremental = yt - (yc * nt / nc if nc > 0 else 0.0)
        curva.append({"fracao_tratada": float(frac), "visitas_incrementais": float(incremental)})
    return curva


def uplift(df: pd.DataFrame, braco: str) -> dict:
    """T-learner: um classificador de visita para o tratado e outro para o controle; uplift previsto =
    diferença das duas probabilidades. Três partes fora da amostra:
      A treina o T-learner · B treina a árvore rasa que destila o uplift em regra · C avalia tudo."""
    dados = df[df.segment.isin([braco, "No E-Mail"])].reset_index(drop=True)
    x = matriz(dados)
    trat = (dados.segment == braco).to_numpy(int)
    y = dados.visit.to_numpy(int)
    estrato = trat * 2 + y
    idx_a, idx_resto = train_test_split(np.arange(len(dados)), test_size=0.6, stratify=estrato, random_state=SEMENTE)
    idx_b, idx_c = train_test_split(idx_resto, test_size=0.5, stratify=estrato[idx_resto], random_state=SEMENTE)

    modelos = {}
    for grupo in (0, 1):
        sel = idx_a[trat[idx_a] == grupo]
        modelos[grupo] = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=15,
                                                        l2_regularization=1.0, random_state=SEMENTE)
        modelos[grupo].fit(x.iloc[sel], y[sel])

    def prever(idx):
        return (modelos[1].predict_proba(x.iloc[idx])[:, 1] - modelos[0].predict_proba(x.iloc[idx])[:, 1])

    curva = qini(prever(idx_c), trat[idx_c], y[idx_c])
    total = curva[-1]["visitas_incrementais"]
    # área entre a curva do modelo e a reta do sorteio aleatório, normalizada pelo total incremental
    area_modelo = np.trapezoid([p["visitas_incrementais"] for p in curva], [p["fracao_tratada"] for p in curva])
    coef_qini = (area_modelo - total / 2) / abs(total)

    arvore = DecisionTreeRegressor(max_depth=2, min_samples_leaf=1500, random_state=SEMENTE)
    arvore.fit(x.iloc[idx_b], prever(idx_b))
    texto_arvore = export_text(arvore, feature_names=list(x.columns), decimals=2)
    folhas_c = arvore.apply(x.iloc[idx_c])
    folhas = []
    for folha in np.unique(folhas_c):
        sel = idx_c[folhas_c == folha]
        c_sel, t_sel = sel[trat[sel] == 0], sel[trat[sel] == 1]
        r = est.comparar_proporcoes(int(y[c_sel].sum()), len(c_sel), int(y[t_sel].sum()), len(t_sel), "visit")
        folhas.append({"folha": int(folha), "regra": regra_da_folha(arvore, list(x.columns), int(folha)),
                       "fracao_da_base": len(sel) / len(idx_c), **r.dict()})
    folhas.sort(key=lambda f: -f["diferenca"])
    return {"braco": braco, "n_treino": len(idx_a), "n_destilacao": len(idx_b), "n_avaliacao": len(idx_c),
            "qini": curva, "coeficiente_qini": float(coef_qini), "arvore": texto_arvore, "folhas": folhas}


def regra_da_folha(arvore: DecisionTreeRegressor, nomes: list[str], folha: int) -> list[str]:
    t = arvore.tree_
    pais = {}
    for no in range(t.node_count):
        for filho, lado in ((t.children_left[no], "<="), (t.children_right[no], ">")):
            if filho != -1:
                pais[filho] = (no, lado)
    regra, no = [], folha
    while no in pais:
        pai, lado = pais[no]
        regra.append(f"{nomes[t.feature[pai]]} {lado} {t.threshold[pai]:.2f}")
        no = pai
    return regra[::-1]


def main() -> None:
    df, rejeitadas = carregar()
    srm = est.teste_srm(df.segment.value_counts().reindex(["Mens E-Mail", "Womens E-Mail", "No E-Mail"]).tolist(),
                        [1 / 3] * 3)
    eq = equilibrio(df)
    efs = efeitos(df)
    primaria = next(c for c in efs["comparacoes"] if c["braco"] == "Mens E-Mail" and c["metrica"] == "visit")
    guard = [c for c in efs["comparacoes"] if c["braco"] == "Mens E-Mail" and c["metrica"] in ("conversion", "spend")]
    para_res = lambda c: est.Resultado(**{k: c[k] for k in est.Resultado.__dataclass_fields__})  # noqa: E731
    decisao = est.decidir(para_res(primaria), MDE_RELATIVO * primaria["controle"], [para_res(g) for g in guard],
                          srm["ok"])
    resultado = {
        "fonte": "Hillstrom / MineThatData E-Mail Analytics Challenge (2008), 64.000 clientes",
        "linhas_validas": len(df), "linhas_rejeitadas": rejeitadas,
        "srm": srm,
        "equilibrio_max_abs": max(abs(l["diferenca_padronizada"]) for l in eq),
        "equilibrio": eq,
        "mde_relativo": MDE_RELATIVO,
        **efs,
        "decisao_mens": decisao,
        "segmentos_mens": segmentos(df, "Mens E-Mail"),
        "uplift_mens": uplift(df, "Mens E-Mail"),
    }
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"válidas {len(df)} · rejeitadas {rejeitadas} · SRM p={srm['p']:.3f} · equilíbrio máx |d|="
          f"{resultado['equilibrio_max_abs']:.3f}")
    for c in efs["comparacoes"]:
        print(f"  {c['braco']:<14} {c['metrica']:<10} {c['controle']:.4f} -> {c['tratamento']:.4f} "
              f"lift {c['lift_relativo']:+.1%} [{c['lift_ic_baixo']:+.1%}, {c['lift_ic_alto']:+.1%}] p_holm={c['p_holm']:.2g}")
    for c in efs["cupac"]:
        print(f"  CUPAC {c['braco']:<14} {c['metrica']:<6} variância -{c['reducao_variancia']:.1%} "
              f"economia de amostra {c['economia_de_amostra']:.1%}")
    print("  decisão (mens, visita):", decisao)
    u = resultado["uplift_mens"]
    print(f"  Qini {u['coeficiente_qini']:.3f}")
    for f in u["folhas"]:
        print(f"   {' e '.join(f['regra'])}: {f['fracao_da_base']:.0%} da base, efeito {f['diferenca']:+.3f} "
              f"[{f['ic_baixo']:+.3f}, {f['ic_alto']:+.3f}]")


if __name__ == "__main__":
    main()
