"""Prova que a suíte pega erro: planta um defeito por vez, roda o pytest e exige que ele FALHE.

Uso: uv run python testes/sabotar.py
Saída 0 = todos os defeitos foram pegos. O arquivo original é restaurado byte a byte, mesmo se algo quebrar.
"""
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

DEFEITOS = [
    ("p-valor com variância de cada braço em vez da combinada", "cross_sell/estatistica.py",
     "p_comb * (1 - p_comb) * (1 / n_c + 1 / n_t)", "pc * (1 - pc) / n_c + pt * (1 - pt) / n_t"),
    ("tamanho de amostra sem o poder", "cross_sell/estatistica.py",
     "(_z(alfa) + stats.norm.ppf(poder)) ** 2", "(_z(alfa)) ** 2"),
    ("Welch trocado por graus de liberdade fixos", "cross_sell/estatistica.py",
     "t = stats.t.ppf(1 - alfa / 2, gl)", "t = stats.t.ppf(1 - alfa / 2, 10)"),
    ("CUPED com theta invertido", "cross_sell/estatistica.py",
     "theta = np.cov(y, x, ddof=1)[0, 1] / x.var(ddof=1)", "theta = np.cov(y, x, ddof=1)[0, 1] / y.var(ddof=1)"),
    ("SRM com corte de 0,05", "cross_sell/estatistica.py", "p >= 0.001", "p >= 0.05"),
    ("decisão ignora guardrail", "cross_sell/estatistica.py", "if piores:", "if False:"),
    ("ritmo do playbook diverge do SQL", "playbooks/cross-sell-espera.yaml",
     "    valor: 7\n", "    valor: 8\n"),
    ("oferta sem desempate pelo mais recente", "cross_sell/playbook.py",
     "key=lambda c: (-c[0], -c[1], c[2])", "key=lambda c: (-c[0], c[2])"),
    ("oferta não exclui departamento", "cross_sell/playbook.py",
     " and departamento not in o.excluir_departamentos", ""),
    ("campo ausente passa calado", "cross_sell/playbook.py",
     'recusas.append(f"sem dado: {regra.campo}")', "pass"),
]


def main() -> int:
    falhas = 0
    for nome, arquivo, antes, depois in DEFEITOS:
        caminho = RAIZ / arquivo
        original = caminho.read_bytes()
        texto = original.decode("utf-8")
        if texto.count(antes) != 1:
            print(f"ERRO  [{nome}] trecho não encontrado uma vez só em {arquivo}")
            falhas += 1
            continue
        try:
            caminho.write_bytes(texto.replace(antes, depois).encode("utf-8"))
            for cache in RAIZ.rglob("__pycache__"):  # .pyc velho pode esconder a troca
                for f in cache.glob("*.pyc"):
                    f.unlink()
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "--no-header", "-p", "no:cacheprovider"],
                               cwd=RAIZ, capture_output=True, text=True)
        finally:
            caminho.write_bytes(original)
        pego = r.returncode != 0
        falhas += not pego
        print(f"{'pego ' if pego else 'NÃO PEGO'}  {nome}")
    print(f"\n{len(DEFEITOS) - falhas}/{len(DEFEITOS)} defeitos pegos")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
