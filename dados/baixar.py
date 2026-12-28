"""Baixa os dois conjuntos públicos usados no projeto para dados/brutos/.

- Hillstrom (MineThatData, 2008): experimento randomizado de e-mail num varejo, 64 mil clientes, 3 braços.
- Instacart Market Basket (2017): 3,4 milhões de pedidos de mercado de 206 mil clientes.
  O Kaggle exige login; o espelho público do Hugging Face tem os mesmos arquivos.

Uso: uv run python dados/baixar.py
Arquivo já baixado com o tamanho esperado não é baixado de novo.
"""
import sys
import time
import urllib.request
from pathlib import Path

PASTA = Path(__file__).parent / "brutos"
HF = "https://huggingface.co/datasets/attik/Instacart-Market-Basket-Analysis/resolve/main/"

# tamanho em bytes conferido na origem em 08/12/2026: download cortado não passa
ARQUIVOS = {
    "hillstrom.csv": ("http://www.minethatdata.com/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv", 3964977),
    "aisles.csv": (HF + "aisles.csv", 2603),
    "departments.csv": (HF + "departments.csv", 270),
    "products.csv": (HF + "products.csv", 2166953),
    "orders.csv": (HF + "orders.csv", 108968645),
    "order_products__train.csv": (HF + "order_products__train.csv", 24680147),
    "order_products__prior.csv": (HF + "order_products__prior.csv", 577550706),
}


def baixar(nome: str, url: str, tamanho: int) -> None:
    destino = PASTA / nome
    if destino.exists() and destino.stat().st_size == tamanho:
        print(f"  ok (já existe) {nome}")
        return
    parcial = destino.with_suffix(".parcial")
    for tentativa in range(4):
        try:
            with urllib.request.urlopen(url, timeout=60) as resposta, open(parcial, "wb") as saida:
                while bloco := resposta.read(1 << 20):
                    saida.write(bloco)
            break
        except OSError as erro:
            espera = 2 ** tentativa * 5
            print(f"  falhou {nome} ({erro}); nova tentativa em {espera}s")
            time.sleep(espera)
    else:
        sys.exit(f"ERRO: não consegui baixar {nome}")
    recebido = parcial.stat().st_size
    if recebido != tamanho:
        sys.exit(f"ERRO: {nome} veio com {recebido} bytes, esperado {tamanho}")
    parcial.replace(destino)
    print(f"  baixado {nome} ({recebido / 1e6:.1f} MB)")


if __name__ == "__main__":
    PASTA.mkdir(parents=True, exist_ok=True)
    for nome, (url, tamanho) in ARQUIVOS.items():
        baixar(nome, url, tamanho)
