"""Captura cada seção do readout em 1920 px para conferência visual (readout/conferencia/secao-*.png).
Uso (Python com Playwright): python readout/capturar_secoes.py
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent
SAIDA = RAIZ / "conferencia"

with sync_playwright() as pw:
    navegador = pw.chromium.launch(channel="chrome")
    pagina = navegador.new_page(viewport={"width": 1920, "height": 1080})
    pagina.goto((RAIZ / "index.html").as_uri())
    pagina.wait_for_timeout(800)
    for id_ in ["capa", "decisao", "tese", "oferta", "desenho", "leitura", "home", "playbook", "metodo"]:
        alvo = pagina.locator("header.capa" if id_ == "capa" else f"#{id_}")
        caixa = alvo.evaluate("el => { const r = el.getBoundingClientRect(); return {y: r.top + window.scrollY, height: r.height}; }")
        pagina.evaluate(f"window.scrollTo(0, {caixa['y']} - 10)")
        pagina.wait_for_timeout(150)
        altura = min(caixa["height"] + 20, 1080)
        pagina.screenshot(path=str(SAIDA / f"secao-{id_}.png"), clip={"x": 0, "y": 0, "width": 1920, "height": altura})
        if caixa["height"] > 1060:  # seção alta: segunda captura da parte de baixo
            pagina.evaluate(f"window.scrollTo(0, {caixa['y'] + caixa['height'] - 1070})")
            pagina.wait_for_timeout(150)
            pagina.screenshot(path=str(SAIDA / f"secao-{id_}-2.png"))
    navegador.close()
print("ok")
