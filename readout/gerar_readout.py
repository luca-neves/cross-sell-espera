"""Gera readout/index.html a partir de saida/*.json e playbooks/*.yaml. Nenhum número é digitado aqui.

DIREÇÃO
Assunto e leitor: estudo de caso de growth (cross-sell na jornada de espera) lido por gestor de growth,
  PM e analista; cada um procura a sua parte (decisão, regra, método).
Regime: bancada de leitura (relatório), largura de PC, sem animação.
Referência concreta: relatório de ensaio clínico randomizado no padrão CONSORT (fluxo de alocação) e o
  forest plot das revisões Cochrane (estimativa + intervalo por subgrupo, linha do efeito geral).
Paleta: papel #f7f8f8, tinta #1c2329, fio #dde1e3, série principal azul-aço #1b6a9c (validada no
  validate_palette da dataviz), contexto cinza #a3abb0 (sempre com valor escrito), estado de atenção #b4462f.
Tipografia: IBM Plex Sans (texto) + IBM Plex Mono (números e regra de código: o playbook É código).
Ordem de leitura: números do topo → decisão → tese → oferta → desenho → leitura de teste real → home →
  playbook → método. Cada seção diz para quem é.
Recusado: cor de marca de app de delivery (o estudo não fala em nome de empresa), cartões iguais com
  ícone, contador animado, gráfico de pizza.
"""
import html
import json
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
SAIDA_HTML = RAIZ / "readout" / "index.html"

AZUL, CINZA, TINTA, FIO, ALERTA = "#1b6a9c", "#a3abb0", "#1c2329", "#dde1e3", "#b4462f"

DEPARTAMENTOS = {
    "produce": "hortifrúti", "dairy eggs": "laticínios e ovos", "snacks": "snacks", "beverages": "bebidas",
    "pantry": "despensa", "frozen": "congelados", "bakery": "padaria", "deli": "frios e rotisseria",
    "canned goods": "enlatados", "dry goods pasta": "massas e secos", "household": "casa e limpeza",
    "meat seafood": "carnes e peixes", "breakfast": "café da manhã", "personal care": "higiene pessoal",
    "international": "internacional", "alcohol": "bebida alcoólica", "babies": "bebês", "pets": "pet",
    "missing": "sem categoria", "bulk": "granel", "other": "outros",
}
CORREDORES = {
    "fresh fruits": "frutas", "fresh vegetables": "legumes e verduras", "packaged vegetables fruits": "frutas e legumes embalados",
    "milk": "leite", "packaged cheese": "queijos embalados", "yogurt": "iogurte", "water seltzer sparkling water": "água e água com gás",
    "soy lactosefree": "bebidas vegetais e sem lactose", "chips pretzels": "salgadinhos", "bread": "pães",
    "refrigerated": "refrigerados", "eggs": "ovos", "frozen produce": "hortifrúti congelado", "crackers": "biscoitos salgados",
    "ice cream ice": "sorvete e gelo", "energy granola bars": "barras de cereal", "packaged produce": "hortifrúti embalado",
    "cereal": "cereais", "lunch meat": "frios fatiados", "soft drinks": "refrigerantes", "cookies cakes": "biscoitos e bolos",
    "fresh herbs": "ervas frescas", "frozen meals": "pratos congelados", "baby food formula": "alimentação infantil",
    "juice nectars": "sucos", "cream": "creme de leite", "other creams cheeses": "cremes e queijos",
}
SEGMENTOS_HILL = {
    "comprou_masc": "linha masculina", "faixa_historico": "gasto no último ano", "recencia": "última compra",
    "cliente_novo": "tempo de cliente", "channel": "canal", "zip_code": "região",
}
VALORES_HILL = {
    "já comprou masc.": "já comprou", "nunca comprou masc.": "nunca comprou", "Multichannel": "multicanal",
    "Phone": "telefone", "Web": "site", "Rural": "rural", "Surburban": "subúrbio", "Urban": "urbana",
}


# ------------------------------------------------------------------ formatação

def num(x: float, casas: int = 0) -> str:
    texto = f"{x:,.{casas}f}"
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


def pct(x: float, casas: int = 1, sinal: bool = False) -> str:
    texto = num(abs(x) * 100, casas) + "%"
    if sinal:
        return ("+" if x >= 0 else "−") + texto
    return ("−" if x < 0 else "") + texto


def pp(x: float, casas: int = 1, sinal: bool = True) -> str:
    texto = num(abs(x) * 100, casas) + " p.p."
    return (("+" if x >= 0 else "−") if sinal else ("−" if x < 0 else "")) + texto


def e(texto) -> str:
    return html.escape(str(texto))


def dep(nome: str) -> str:
    return DEPARTAMENTOS.get(nome, nome)


def cor(nome: str) -> str:
    return CORREDORES.get(nome, nome)


# ------------------------------------------------------------------ gráficos (SVG escrito à mão)

def forest(linhas: list[dict], geral: float, largura: int = 640) -> str:
    """Forest plot do efeito ABSOLUTO (p.p.) por subgrupo, com a linha do efeito geral."""
    esq, dir_, topo, alt_linha = 230, 130, 34, 30
    altura = topo + alt_linha * len(linhas) + 46
    x_max = max(l["ic_alto"] for l in linhas) * 1.08
    escala = lambda v: esq + (v / x_max) * (largura - esq - dir_)  # noqa: E731
    partes = [f'<svg class="grafico" viewBox="0 0 {largura} {altura}" width="{largura}" height="{altura}" role="img" '
              f'aria-label="Efeito absoluto do e-mail na visita por subgrupo, com intervalo de 95%">']
    for v in [0, 0.02, 0.04, 0.06, 0.08, 0.10]:
        if v <= x_max:
            x = escala(v)
            partes.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{topo - 8}" y2="{altura - 40}" stroke="{FIO}" />')
            partes.append(f'<text x="{x:.1f}" y="{altura - 22}" class="eixo" text-anchor="middle">{num(v * 100)}</text>')
    xg = escala(geral)
    partes.append(f'<line x1="{xg:.1f}" x2="{xg:.1f}" y1="{topo - 14}" y2="{altura - 40}" stroke="{TINTA}" stroke-dasharray="4 4" />')
    partes.append(f'<text x="{xg + 6:.1f}" y="{topo - 18}" class="rotulo-g">geral {pp(geral)}</text>')
    partes.append(f'<text x="{largura - dir_ + 14}" y="{topo - 18}" class="rotulo-g">lift relativo</text>')
    grupo_anterior = None
    for i, l in enumerate(linhas):
        y = topo + i * alt_linha + alt_linha / 2
        if l["grupo"] != grupo_anterior:
            partes.append(f'<text x="0" y="{y + 4:.1f}" class="grupo">{e(l["grupo"])}</text>')
            grupo_anterior = l["grupo"]
        partes.append(f'<text x="{esq - 12}" y="{y + 4:.1f}" class="rotulo" text-anchor="end">{e(l["valor"])}</text>')
        x0, x1, xm = escala(l["ic_baixo"]), escala(l["ic_alto"]), escala(l["diferenca"])
        dica = (f'{l["grupo"]} · {l["valor"]}: {pp(l["diferenca"])} (IC {pp(l["ic_baixo"])} a {pp(l["ic_alto"])}), '
                f'lift {pct(l["lift_relativo"], 0, True)}, n = {num(l["n"])}')
        partes.append(f'<g><title>{e(dica)}</title><line x1="{x0:.1f}" x2="{x1:.1f}" y1="{y:.1f}" y2="{y:.1f}" '
                      f'stroke="{AZUL}" stroke-width="2" stroke-linecap="round" />'
                      f'<rect x="{xm - 5:.1f}" y="{y - 5:.1f}" width="10" height="10" fill="{AZUL}" stroke="#fff" stroke-width="2" />'
                      f'<rect x="{x0:.1f}" y="{y - 12:.1f}" width="{max(x1 - x0, 12):.1f}" height="24" fill="transparent" /></g>')
        partes.append(f'<text x="{largura - dir_ + 14}" y="{y + 4:.1f}" class="valor">{pct(l["lift_relativo"], 0, True)}</text>')
    partes.append(f'<text x="{(esq + largura - dir_) / 2:.1f}" y="{altura - 4}" class="eixo" text-anchor="middle">'
                  f'efeito na taxa de visita (p.p.)</text></svg>')
    return "".join(partes)


def qini(curva: list[dict], largura: int = 560, altura: int = 300) -> str:
    esq, baixo, topo, dir_ = 52, 40, 20, 110
    total = curva[-1]["visitas_incrementais"]
    y_max = max(max(p["visitas_incrementais"] for p in curva), total) * 1.1
    ex = lambda f: esq + f * (largura - esq - dir_)  # noqa: E731
    ey = lambda v: altura - baixo - v / y_max * (altura - baixo - topo)  # noqa: E731
    partes = [f'<svg class="grafico" viewBox="0 0 {largura} {altura}" width="{largura}" height="{altura}" role="img" '
              f'aria-label="Curva Qini do modelo de uplift contra o sorteio aleatório">']
    for v in range(0, int(y_max) + 1, 100):
        partes.append(f'<line x1="{esq}" x2="{largura - dir_}" y1="{ey(v):.1f}" y2="{ey(v):.1f}" stroke="{FIO}" />'
                      f'<text x="{esq - 8}" y="{ey(v) + 4:.1f}" class="eixo" text-anchor="end">{num(v)}</text>')
    for f in [0, 0.25, 0.5, 0.75, 1]:
        partes.append(f'<text x="{ex(f):.1f}" y="{altura - baixo + 18}" class="eixo" text-anchor="middle">{num(f * 100)}%</text>')
    partes.append(f'<line x1="{ex(0)}" y1="{ey(0)}" x2="{ex(1):.1f}" y2="{ey(total):.1f}" stroke="{CINZA}" stroke-width="2" stroke-dasharray="6 5" />')
    pontos = " ".join(f'{ex(p["fracao_tratada"]):.1f},{ey(p["visitas_incrementais"]):.1f}' for p in curva)
    partes.append(f'<polyline points="{pontos}" fill="none" stroke="{AZUL}" stroke-width="2" stroke-linejoin="round" />')
    for p in curva[1:]:
        partes.append(f'<circle cx="{ex(p["fracao_tratada"]):.1f}" cy="{ey(p["visitas_incrementais"]):.1f}" r="6" fill="transparent">'
                      f'<title>tratando {num(p["fracao_tratada"] * 100)}% com maior uplift previsto: '
                      f'{num(p["visitas_incrementais"])} visitas incrementais</title></circle>')
    partes.append(f'<text x="{ex(1) + 8:.1f}" y="{ey(total) - 6:.1f}" class="valor">{num(total)} visitas</text>'
                  f'<text x="{ex(1) + 8:.1f}" y="{ey(total) + 10:.1f}" class="rotulo-c">base inteira</text>'
                  f'<text x="{ex(0.75):.1f}" y="{ey(curva[15]["visitas_incrementais"]) + 22:.1f}" class="rotulo-g">modelo de uplift</text>'
                  f'<text x="{ex(0.30):.1f}" y="{ey(total * 0.30) - 14:.1f}" class="rotulo-c" text-anchor="end">tratar ao acaso</text>')
    meio = curva[len(curva) // 2]
    partes.append(f'<text x="{ex(0.5):.1f}" y="{ey(meio["visitas_incrementais"]) - 12:.1f}" class="rotulo-g" text-anchor="end">'
                  f'50%: {num(meio["visitas_incrementais"])}</text>')
    partes.append(f'<text x="{(esq + largura - dir_) / 2:.1f}" y="{altura - 4}" class="eixo" text-anchor="middle">'
                  f'fração da base tratada, do maior ao menor uplift previsto</text></svg>')
    return "".join(partes)


def faixas_ciclo(linhas: list[dict], largura: int = 640) -> str:
    esq, dir_, topo, alt = 150, 70, 26, 24
    altura = topo + alt * len(linhas) + 44
    x_max = 60
    ex = lambda v: esq + min(v, x_max) / x_max * (largura - esq - dir_)  # noqa: E731
    partes = [f'<svg class="grafico" viewBox="0 0 {largura} {altura}" width="{largura}" height="{altura}" role="img" '
              f'aria-label="Dias entre duas compras do mesmo corredor, por departamento: quartis e mediana">']
    for v in range(0, x_max + 1, 7):
        partes.append(f'<line x1="{ex(v):.1f}" x2="{ex(v):.1f}" y1="{topo - 6}" y2="{altura - 38}" stroke="{FIO}" />'
                      f'<text x="{ex(v):.1f}" y="{altura - 22}" class="eixo" text-anchor="middle">{v}</text>')
    partes.append(f'<text x="{largura - dir_ + 10}" y="{topo - 10}" class="rotulo-g">mediana</text>')
    for i, l in enumerate(linhas):
        y = topo + i * alt + alt / 2
        partes.append(f'<text x="{esq - 10}" y="{y + 4:.1f}" class="rotulo" text-anchor="end">{e(dep(l["department"]))}</text>')
        x0, x1, xm = ex(l["p25"]), ex(l["p75"]), ex(l["mediana"])
        partes.append(f'<g><title>{e(dep(l["department"]))}: mediana {num(l["mediana"])} dias, metade das recompras entre '
                      f'{num(l["p25"])} e {num(l["p75"])} dias ({num(l["recompras"])} recompras)</title>'
                      f'<rect x="{x0:.1f}" y="{y - 6:.1f}" width="{x1 - x0:.1f}" height="12" rx="4" fill="{AZUL}" fill-opacity="0.28" />'
                      f'<rect x="{xm - 1.5:.1f}" y="{y - 9:.1f}" width="3" height="18" fill="{AZUL}" /></g>'
                      f'<text x="{largura - dir_ + 10}" y="{y + 4:.1f}" class="valor">{num(l["mediana"])} d</text>')
    partes.append(f'<text x="{(esq + largura - dir_) / 2:.1f}" y="{altura - 4}" class="eixo" text-anchor="middle">'
                  f'dias entre duas compras do mesmo corredor (faixa = metade central)</text></svg>')
    return "".join(partes)


def barras_pares(itens: list[tuple[str, float, float]], nome_a: str, nome_b: str) -> str:
    """Pares de barras horizontais (série principal × contexto) com o valor escrito em cada barra."""
    linhas = []
    for rotulo, a, b in itens:
        linhas.append(f'''<div class="par"><div class="par-rotulo">{e(rotulo)}</div>
          <div class="barra-linha"><span class="barra" style="--v:{a:.4f};--c:{AZUL}"></span><span class="barra-valor">{pct(a)}</span><span class="serie">{e(nome_a)}</span></div>
          <div class="barra-linha"><span class="barra" style="--v:{b:.4f};--c:{CINZA}"></span><span class="barra-valor">{pct(b)}</span><span class="serie">{e(nome_b)}</span></div></div>''')
    return '<div class="pares">' + "".join(linhas) + "</div>"


# ------------------------------------------------------------------ seções

def secao(id_: str, numero: str, titulo: str, leitor: str, corpo: str) -> str:
    return f'''<section id="{id_}"><header class="sec-topo"><span class="sec-num">{numero}</span>
      <h2>{titulo}</h2><span class="leitor">{leitor}</span></header>{corpo}</section>'''


def main() -> None:
    tese = json.loads((RAIZ / "saida" / "tese.json").read_text(encoding="utf-8"))
    exp = json.loads((RAIZ / "saida" / "experimento.json").read_text(encoding="utf-8"))
    des = json.loads((RAIZ / "saida" / "desenho.json").read_text(encoding="utf-8"))
    pb_espera = yaml.safe_load((RAIZ / "playbooks" / "cross-sell-espera.yaml").read_text(encoding="utf-8"))
    pb_home = yaml.safe_load((RAIZ / "playbooks" / "lembrete-home-pos-pedido.yaml").read_text(encoding="utf-8"))

    base, vr, conc, eleg = tese["base"], tese["volta_rapida"], tese["concentracao"], tese["elegiveis"]
    bt = tese["backtest"]
    bt_p, bt_m = bt["personalizado"]["volta_rapida_elegiveis"], bt["mais_vendidos"]["volta_rapida_elegiveis"]
    mens = {c["metrica"]: c for c in exp["comparacoes"] if c["braco"] == "Mens E-Mail"}
    womens = {c["metrica"]: c for c in exp["comparacoes"] if c["braco"] == "Womens E-Mail"}
    linha_mde = next(l for l in des["tabela"] if abs(l["mde_relativo"] - des["mde_do_playbook"]) < 1e-9)
    seg_lifts = [s["lift_relativo"] for s in exp["segmentos_mens"]]
    seg_difs = [s["diferenca"] for s in exp["segmentos_mens"]]
    upl = exp["uplift_mens"]
    cupac_visita = next(c for c in exp["cupac"] if c["braco"] == "Mens E-Mail" and c["metrica"] == "visit")

    # ---------------- topo
    topo = f'''<header class="capa">
      <p class="sobretitulo">Estudo de caso · growth e experimentação · dados públicos reais</p>
      <h1>Cross-sell na espera do pedido: da tese ao playbook</h1>
      <p class="linha-fina">O cliente faz o pedido e, até ele chegar, existe uma janela em que ainda dá para incluir itens. Este estudo mede,
      em {num(base["pedidos_validos"] / 1e6, 1)} milhões de pedidos de mercado, quanto da demanda escapa dessa janela e volta num segundo pedido,
      desenha o teste A/B que validaria a oferta e mostra a leitura completa de um experimento randomizado real.</p>
      <dl class="destaques">
        <div><dt>pedidos seguintes que chegam em até 1 dia</dt><dd>{pct(vr["taxa_volta_rapida"])}</dd>
          <p>{num(vr["voltas_rapidas"])} de {num(vr["pares_pedido_seguinte"])}</p></div>
        <div><dt>dessas voltas trazem um corredor que o cliente já comprava</dt><dd>{pct(vr["voltas_com_esquecido_previsivel"], 0)}</dd>
          <p>comprado 2 ou mais vezes antes: dava para oferecer</p></div>
        <div><dt>dos pedidos concentram {pct(sum(r["fatia_volta_previsivel"] for r in tese["segmentos"] if r["ritmo"].startswith("1)") and not r["tempo_de_casa"].startswith("1)")), 0)} dessa demanda</dt>
          <dd>{pct(eleg["fracao_pedidos_elegiveis"], 0)}</dd><p>cliente semanal com 4+ pedidos: o critério de elegibilidade</p></div>
        <div><dt>das voltas rápidas acertadas pela oferta personalizada</dt><dd>{pct(bt_p["taxa_acerto_algum"], 0)}</dd>
          <p>contra {pct(bt_m["taxa_acerto_algum"], 0)} oferecendo os mais vendidos</p></div>
      </dl>
      <p class="fonte">Fontes: Instacart Market Basket Analysis (2017, {num(base["clientes"])} clientes, {num(base["itens_validos"] / 1e6, 1)} mi de itens) ·
      Hillstrom/MineThatData E-Mail Challenge (2008, {num(exp["linhas_validas"])} clientes sorteados). Nenhum dado de empresa em que o autor trabalhou.</p>
    </header>'''

    # ---------------- 1. decisão
    s1 = secao("decisao", "1", "O que este estudo recomenda", "liderança", f'''
      <ol class="decisoes">
        <li><strong>Há demanda escapando do pedido.</strong> {pct(vr["taxa_volta_rapida"])} dos pedidos seguintes chegam em até 1 dia
          ({num(vr["voltas_mesmo_dia"])} no mesmo dia). Em {pct(vr["voltas_com_esquecido_previsivel"], 0)} dessas voltas há um corredor que o
          cliente já tinha comprado 2+ vezes e que não estava no primeiro pedido: é um item previsível que gerou uma segunda entrega.</li>
        <li><strong>Começar por quem concentra o problema.</strong> O cliente semanal com 4 ou mais pedidos é {pct(eleg["fracao_pedidos_elegiveis"], 0)} dos
          pedidos e {pct(sum(r["fatia_volta_previsivel"] for r in tese["segmentos"] if r["ritmo"].startswith("1)") and not r["tempo_de_casa"].startswith("1)")), 0)}
          das voltas rápidas previsíveis. Entre eles, {pct(eleg["taxa_volta_rapida_elegiveis"])} dos pedidos têm volta rápida.</li>
        <li><strong>Oferecer o habitual que falta no carrinho, não o mais vendido.</strong> Os 3 corredores mais comprados pelo cliente e ausentes do
          carrinho aparecem na volta rápida em {pct(bt_p["taxa_acerto_algum"], 0)} dos casos; os 3 mais vendidos da loja, em {pct(bt_m["taxa_acerto_algum"], 0)}.</li>
        <li><strong>Testar antes de escalar, sorteando por cliente.</strong> Para ver uma queda de {pct(des["mde_do_playbook"], 0)} na volta rápida são
          {num(linha_mde["pedidos_por_braco_com_cuped"])} pedidos por braço (já com CUPED), duração mínima de {pb_espera["desenho"]["duracao_minima_dias"]} dias.
          Guardrails: atraso de entrega, cancelamento e contato com o suporte.</li>
        <li><strong>Na leitura, olhar o efeito absoluto.</strong> No teste real analisado, o lift relativo por segmento variou de
          {pct(min(seg_lifts), 0, True)} a {pct(max(seg_lifts), 0, True)}, mas o efeito absoluto ficou entre {pp(min(seg_difs))} e {pp(max(seg_difs))}
          em todos. O modelo de uplift não achou um grupo melhor que outro: a decisão foi escalar para todos.</li>
      </ol>''')

    # ---------------- 2. tese
    funil = [("pedidos com um pedido seguinte", vr["pares_pedido_seguinte"], 1.0),
             ("seguinte chega em até 1 dia (volta rápida)", vr["voltas_rapidas"], vr["taxa_volta_rapida"]),
             ("volta traz corredor que não estava no 1º pedido", vr["voltas_rapidas"] * vr["voltas_com_corredor_novo"], vr["voltas_com_corredor_novo"]),
             ("esse corredor já tinha sido comprado 2+ vezes", vr["voltas_rapidas"] * vr["voltas_com_esquecido_previsivel"], vr["voltas_com_esquecido_previsivel"])]
    funil_html = "".join(
        f'''<div class="funil-linha"><span class="funil-rotulo">{e(r)}</span>
            <span class="funil-barra"><span style="--v:{q / funil[0][1]:.5f}"></span></span>
            <span class="funil-num">{num(q)}</span><span class="funil-taxa">{"" if i == 0 else pct(t) + (" do total" if i == 1 else " das voltas")}</span></div>'''
        for i, (r, q, t) in enumerate(funil))
    segs = tese["segmentos"]
    tempos = sorted({s["tempo_de_casa"] for s in segs})
    ritmos = sorted({s["ritmo"] for s in segs})
    max_taxa = max(s["taxa_volta_com_previsivel"] for s in segs)
    celulas = []
    for t in tempos:
        tds = []
        for r in ritmos:
            s = next((x for x in segs if x["tempo_de_casa"] == t and x["ritmo"] == r), None)
            if s is None:
                tds.append('<td class="vazio">—</td>')
                continue
            elegivel = r.startswith("1)") and not t.startswith("1)")
            tds.append(f'''<td class="{"elegivel" if elegivel else ""}" style="--i:{s["taxa_volta_com_previsivel"] / max_taxa:.3f}">
                <b>{pct(s["taxa_volta_com_previsivel"])}</b><small>{pct(s["fatia_pedidos"])} dos pedidos ·
                {pct(s["fatia_volta_previsivel"])} da demanda</small></td>''')
        celulas.append(f'<tr><th scope="row">{e(t[3:])}</th>{"".join(tds)}</tr>')
    matriz = f'''<table class="matriz"><caption>Pedidos com volta rápida previsível, por tempo de casa e ritmo do cliente até aquele pedido.
        Contorno = elegível no playbook.</caption>
        <thead><tr><th scope="col">pedidos até aqui</th>{"".join(f'<th scope="col">{e(r[3:])}</th>' for r in ritmos)}</tr></thead>
        <tbody>{"".join(celulas)}</tbody></table>'''
    deps = conc["departamentos"]
    linhas_dep = "".join(
        f'''<tr><td>{e(dep(d["department"]))}</td><td class="n">{pct(d["fatia_presenca"])}</td><td class="n">{pct(d["fatia_esquecido"])}</td>
            <td class="n"><span class="idx {"alto" if d["indice_esquecimento"] >= 1.08 else ""}">{num(d["indice_esquecimento"], 2)}</span></td></tr>'''
        for d in sorted(deps, key=lambda d: -d["indice_esquecimento"]) if d["fatia_presenca"] >= 0.01)
    s2 = secao("tese", "2", "A tese: a demanda que volta num segundo pedido", "growth e produto", f'''
      <div class="duas" style="--colunas:minmax(0,1.15fr) minmax(0,1fr)">
        <div><h3>Do pedido à volta rápida</h3><div class="funil">{funil_html}</div>
          <p class="nota">Volta rápida = pedido seguinte do mesmo cliente com <code>days_since_prior_order ≤ 1</code>. Corredor (134 no catálogo) é o
          nível da oferta: produto exato erra marca e tamanho; departamento (21) é largo demais. Em média a volta traz
          {num(vr["corredores_novos_por_volta"], 1)} corredores novos e {pct(vr["fracao_esquecido_previsivel"], 0)} deles são previsíveis.</p>
          <h3>Em que categoria o cliente mais esquece</h3>
          <table class="tabela"><thead><tr><th>departamento</th><th class="n">fatia dos pedidos</th><th class="n">fatia do esquecido</th>
            <th class="n">índice</th></tr></thead><tbody>{linhas_dep}</tbody></table>
          <p class="nota">Índice = fatia do esquecido previsível ÷ fatia de presença nos pedidos. Acima de 1, a categoria é esquecida mais do
          que pesa na cesta. Bebida alcoólica tem o maior índice e fica fora da oferta automática (confirmação de idade na entrega).
          Departamentos com menos de 1% dos pedidos não aparecem.</p></div>
        <div><h3>Quem esquece: o 80/20 da elegibilidade</h3>{matriz}
          <p class="nota">Segmento calculado só com o que se sabia até o pedido (sem olhar o futuro). Ritmo = dias acumulados ÷ pedidos anteriores.
          O cliente com 1 a 3 pedidos quase não tem volta previsível: falta histórico para prever o que ofertar.</p></div>
      </div>''')

    # ---------------- 3. oferta
    top = conc["top_corredores"][:10]
    linhas_top = "".join(f'<tr><td>{e(cor(t["aisle"]))}</td><td>{e(dep(t["department"]))}</td><td class="n">{num(t["ocorrencias"])}</td>'
                         f'<td class="n">{pct(t["acumulado"], 0)}</td></tr>' for t in top)
    s3 = secao("oferta", "3", "O que oferecer na espera", "growth, produto e dados", f'''
      <div class="duas" style="--colunas:minmax(0,1fr) minmax(0,1fr)">
        <div><h3>Backtest nas {num(bt_p["pares"])} voltas rápidas dos clientes elegíveis</h3>
          {barras_pares([("a volta traz ao menos 1 dos 3 corredores ofertados", bt_p["taxa_acerto_algum"], bt_m["taxa_acerto_algum"]),
                         ("corredores ofertados que estavam na volta (precisão)", bt_p["precisao"], bt_m["precisao"]),
                         ("corredores novos da volta cobertos pela oferta", bt_p["cobertura_do_esquecido"], bt_m["cobertura_do_esquecido"])],
                        "habitual fora do carrinho", "mais vendidos fora do carrinho")}
          <p class="nota">No pedido k, a oferta personalizada lista os {bt["top_k"]} corredores que o cliente mais comprou antes (desempate: o mais recente)
          e que não estão no carrinho. A linha de base lista os {bt["top_k"]} mais vendidos da loja fora do carrinho. Acerto = o corredor aparece no
          pedido de volta. A mesma regra roda em Python no motor do playbook, e um teste confere que as duas dão a mesma lista em 3 mil pedidos reais.</p></div>
        <div><h3>Onde está o volume: {conc["corredores_para_80pct"]} de {conc["corredores_com_esquecido"]} corredores fazem 80%</h3>
          <table class="tabela"><thead><tr><th>corredor</th><th>departamento</th><th class="n">voltas com esse esquecido</th><th class="n">acumulado</th></tr></thead>
          <tbody>{linhas_top}</tbody></table>
          <p class="nota">Esquecido previsível contado por volta rápida. Hortifrúti e laticínios lideram em volume porque estão em quase toda cesta;
          por isso o índice da seção 2 compara com a presença.</p></div>
      </div>''')

    # ---------------- 4. desenho
    deff = des["efeito_de_desenho"]
    linhas_des = "".join(
        f'''<tr class="{"destaque" if l is linha_mde else ""}"><td class="n">{pct(l["mde_relativo"], 0)}</td><td class="n">{pp(-l["efeito_absoluto_pp"] / 100, 2)}</td>
            <td class="n">{num(l["pedidos_por_braco_ingenuo"])}</td><td class="n">{num(l["pedidos_por_braco_sorteio_por_cliente"])}</td>
            <td class="n">{num(l["pedidos_por_braco_com_cuped"])}</td>
            {"".join(f'<td class="n">{l["dias_por_trafego"][str(t)]}</td>' for t in des["trafego_cenarios_premissa"])}</tr>'''
        for l in des["tabela"])
    metr = pb_espera["metricas"]
    s4 = secao("desenho", "4", "O teste A/B da espera", "growth, produto e dados", f'''
      <div class="duas" style="--colunas:minmax(0,1fr) minmax(0,1fr)">
        <div><h3>Hipótese</h3><p class="hipotese">{e(pb_espera["hipotese"])}</p></div>
          <div><h3>Ficha do teste</h3><dl class="ficha">
            <dt>unidade</dt><dd>{e(pb_espera["desenho"]["unidade"])}: {e(pb_espera["desenho"]["porque_unidade"])}</dd>
            <dt>primária</dt><dd>{e(metr["primaria"]["descricao"])}. Linha de base entre elegíveis: <b>{pct(des["linha_de_base"])}</b>.</dd>
            <dt>secundárias</dt><dd>{e("; ".join(m["nome"].replace("_", " ") + (f" ({m['descricao']})" if m.get("descricao") else "") for m in metr["secundarias"]))}</dd>
            <dt>guardrails</dt><dd>{e("; ".join(m["nome"].replace("_", " ") + (f" ({m['descricao']})" if m.get("descricao") else "") for m in metr["guardrails"]))}</dd>
            <dt>decisão</dt><dd>{e(pb_espera["decisao"]["regra"])}</dd>
          </dl></div>
      </div>
      <div class="cheia"><h3>Quantos pedidos e quantos dias</h3>
          <table class="tabela"><thead><tr><th class="n">queda mínima detectável</th><th class="n">em p.p.</th><th class="n">pedidos/braço se independentes</th>
            <th class="n">sorteio por cliente</th><th class="n">com CUPED</th>
            {"".join(f'<th class="n">dias com {num(t)}/dia</th>' for t in des["trafego_cenarios_premissa"])}</tr></thead><tbody>{linhas_des}</tbody></table>
          <p class="nota premissa">Premissa: o tráfego de pedidos elegíveis por dia não vem do dado; as três colunas de dias são cenários.
          Duração arredondada para semanas cheias e nunca abaixo de 7 dias (a compra tem ciclo semanal).</p>
          <p class="nota"><b>Por que o sorteio por cliente custa {num(deff["efeito_de_desenho"], 2)}× a amostra.</b> Numa janela de {deff["janela_dias"]} dias o cliente
          elegível faz {num(deff["pedidos_por_cliente"], 2)} pedidos, e quem mais volta rápido é quem mais faz pedidos: os pedidos do mesmo cliente não
          são independentes. O fator foi medido no Instacart pelo método delta e conferido por bootstrap de clientes (diferença menor que 1%).
          <b>CUPED</b> com a taxa de volta rápida do próprio cliente antes do teste remove {pct(des["reducao_variancia_cuped"])} da variância
          (correlação {num(eleg["correlacao_covariavel"], 2)}), medido por pedido.</p></div>''')

    # ---------------- 5. leitura de teste real
    srm, eq = exp["srm"], exp["equilibrio_max_abs"]
    braços = [("e-mail linha masculina", srm["observados"][0]), ("e-mail linha feminina", srm["observados"][1]), ("sem e-mail (controle)", srm["observados"][2])]
    consort = f'''<div class="consort"><div class="caixa topo-c">{num(exp["linhas_validas"])} clientes que compraram nos últimos 12 meses
        <small>{num(exp["linhas_rejeitadas"])} linhas rejeitadas na validação</small></div>
      <div class="caixa meio-c">sorteio em 3 braços de ⅓ · SRM qui² p = {num(srm["p"], 2)} · maior diferença padronizada entre braços {num(eq, 3)}</div>
      <div class="braços">{"".join(f'<div class="caixa">{e(n)}<b>{num(q)}</b></div>' for n, q in braços)}</div></div>'''
    nomes_m = {"visit": "visitou o site em 2 semanas", "conversion": "comprou", "spend": "gasto por cliente (US$)"}
    linhas_res = []
    for braco_nome, dados in [("masculina", mens), ("feminina", womens)]:
        for m in ["visit", "conversion", "spend"]:
            c = dados[m]
            fmt = (lambda v: num(v, 2)) if m == "spend" else (lambda v: pct(v, 2))
            linhas_res.append(f'''<tr><td>{braco_nome}</td><td>{nomes_m[m]}</td><td class="n">{fmt(c["controle"])}</td><td class="n">{fmt(c["tratamento"])}</td>
                <td class="n">{pct(c["lift_relativo"], 0, True)}</td><td class="n">{pct(c["lift_ic_baixo"], 0, True)} a {pct(c["lift_ic_alto"], 0, True)}</td>
                <td class="n">{"&lt; 0,001" if c["p_holm"] < 0.001 else num(c["p_holm"], 3)}</td></tr>''')
    rotulos_seg = []
    for s in exp["segmentos_mens"]:
        rotulos_seg.append({**s, "grupo": SEGMENTOS_HILL[s["dimensao"]], "valor": VALORES_HILL.get(s["valor"], s["valor"]),
                            "n": s["n_controle"] + s["n_tratamento"]})
    folhas = upl["folhas"]
    dec = exp["decisao_mens"]
    s5 = secao("leitura", "5", "Lendo um teste A/B real, do sorteio à decisão", "dados e growth", f'''
      <p class="intro">Ainda não há dado público de um teste de cross-sell na espera. Para mostrar a leitura inteira com um experimento de verdade, a
      mesma rotina do playbook roda sobre o Hillstrom: um varejo sorteou {num(exp["linhas_validas"])} clientes entre um e-mail da linha masculina, um da
      linha feminina e nenhum e-mail, e mediu visita, compra e gasto nas duas semanas seguintes.</p>
      <div class="duas" style="--colunas:minmax(0,1fr) minmax(0,1.3fr)">
        <div><h3>Validade: o sorteio saiu como planejado?</h3>{consort}
          <p class="nota">SRM: qui² contra ⅓ por braço, alarme só abaixo de p = 0,001. Equilíbrio: diferença padronizada de cada variável de antes
          do teste (recência, gasto, canal, região, cliente novo) entre cada braço e o controle; acima de 0,1 o grupo estaria desequilibrado.</p></div>
        <div><h3>Efeito nos dois braços</h3>
          <table class="tabela"><thead><tr><th>e-mail</th><th>métrica</th><th class="n">controle</th><th class="n">tratado</th><th class="n">lift</th>
            <th class="n">IC 95% do lift</th><th class="n">p (Holm)</th></tr></thead><tbody>{"".join(linhas_res)}</tbody></table>
          <p class="nota">Proporções: z com variância combinada e IC de Wald; lift relativo com IC pelo método delta. Gasto: Welch. Holm corrige
          os dois braços contra o mesmo controle. CUPAC (CUPED com a previsão de um modelo feita só com variáveis de antes do teste) reduziu a
          variância da visita em {pct(cupac_visita["reducao_variancia"])}: o histórico deste varejo explica pouco a visita, e o ganho foi
          reportado como saiu.</p>
          <div class="decisao-caixa"><span>decisão pela regra do playbook</span><b>{e(dec["decisao"])}</b><p>{e(dec["motivo"])}; guardrails
          (compra e gasto) também subiram.</p></div></div>
      </div>
      <div class="duas" style="--colunas:minmax(0,1.2fr) minmax(0,1fr)">
        <div><h3>Para quem funciona: efeito absoluto por subgrupo (e-mail masculino)</h3>{forest(rotulos_seg, mens["visit"]["diferenca"])}
          <p class="nota">Os intervalos se sobrepõem e ficam em volta do efeito geral. O lift relativo, à direita, parece dizer que o cliente novo
          responde muito mais ({pct(next(s["lift_relativo"] for s in exp["segmentos_mens"] if s["valor"] == "novo (12 meses)"), 0, True)}), mas é
          só a base menor: em pontos percentuais o ganho é o mesmo. Segmentar pelo lift relativo levaria a priorizar o grupo errado.
          Benjamini-Hochberg nos {len(exp["segmentos_mens"])} recortes.</p></div>
        <div><h3>Modelo de uplift: existe um grupo melhor para tratar?</h3>{qini(upl["qini"])}
          <p class="nota">T-learner (dois gradient boosting, tratado e controle) treinado em {num(upl["n_treino"])} clientes e avaliado em
          {num(upl["n_avaliacao"])} que ele não viu. Coeficiente Qini {num(upl["coeficiente_qini"], 3)}: ordenar pelo uplift previsto não junta
          mais visitas incrementais do que tratar ao acaso. Uma árvore rasa destilou o modelo em regras ({"; ".join(
          f'{pct(f["fracao_da_base"], 0)} da base: {pp(f["diferenca"])}' for f in folhas)}), todas com o mesmo efeito dentro do erro.
          Com efeito homogêneo e disparo barato, a elegibilidade deste tratamento é a base inteira.</p></div>
      </div>''')

    # ---------------- 6. home pós-pedido
    ciclo = [c for c in tese["ciclo_recompra"] if c["recompras"] >= 100_000]
    s6 = secao("home", "6", "Home pós-pedido: quando lembrar de repor", "growth e CRM", f'''
      <div class="duas" style="--colunas:minmax(0,1.2fr) minmax(0,1fr)">
        <div>{faixas_ciclo(ciclo)}</div>
        <div><h3>A segunda tese, com o mesmo método</h3><p class="hipotese">{e(pb_home["hipotese"])}</p>
          <p class="nota">O ciclo é o intervalo entre duas compras do mesmo corredor pelo mesmo cliente. Hortifrúti volta em uma mediana de
          {num(next(c["mediana"] for c in ciclo if c["department"] == "produce"))} dias; despensa, casa e higiene passam de 4 semanas. O lembrete
          na home sai no dia em que o ciclo do departamento vence, e o teste usa o próprio intervalo do cliente antes do teste como covariável.
          Limite do dado: o Instacart corta o intervalo entre pedidos em 30 dias, então o ciclo longo está subestimado.
          Departamentos com menos de 100 mil recompras não aparecem.</p></div>
      </div>''')

    # ---------------- 7. playbook
    def regras_html(pbk):
        return "".join(f'''<tr><td><code>{e(r["campo"])} {e(r["operador"])} {e(r["valor"])}</code></td><td>{e(r["porque"])}</td></tr>'''
                       for r in pbk["elegibilidade"])
    escala = "".join(f'<li><b>{e(f["fase"])}</b> · {pct(f["fracao_trafego"], 0)} do tráfego'
                     f'{"" if f["dias"] is None else " · " + str(f["dias"]) + " dias"} · {e(f["condicao"])}</li>'
                     for f in pb_espera["escala"])
    s7 = secao("playbook", "7", "O playbook: a regra que o time de negócio lê e o sistema executa", "produto e tecnologia", f'''
      <div class="duas" style="--colunas:minmax(0,1.3fr) minmax(0,1fr)">
        <div><h3>Elegibilidade · <code>playbooks/cross-sell-espera.yaml</code></h3>
          <table class="tabela regras"><thead><tr><th>critério</th><th>por quê</th></tr></thead><tbody>{regras_html(pb_espera)}</tbody></table>
          <h3>Oferta</h3><p><code>{e(pb_espera["oferta"]["tipo"])}</code> · top {pb_espera["oferta"]["top_k"]} · desempate pelo mais recente ·
          fora: {e(", ".join(dep(d) for d in pb_espera["oferta"]["excluir_departamentos"]))}. {e(pb_espera["oferta"]["porque_exclusao"])}</p>
          <h3>Escala</h3><ol class="escala">{escala}</ol></div>
        <div><h3>Como o sistema usa</h3>
<pre class="codigo">from cross_sell import playbook as pb

espera = pb.carregar("playbooks/cross-sell-espera.yaml")
ok, motivos = pb.avaliar(espera, {{
    "pedidos_anteriores": 5,
    "ritmo_medio_dias": 6.5,
    "status_pedido": "em_separacao",
}})
ofertas = pb.ofertar(espera, historico, carrinho)</pre>
          <p class="nota">O YAML é validado com Pydantic: critério sem "porquê", guardrail ausente ou alfa fora da faixa não carregam. Campo
          que falta recusa a elegibilidade e diz qual foi, em vez de passar calado. Mudar a regra é mudar um arquivo revisado, e o teste
          que compara o motor com o SQL da análise falha se os dois divergirem.</p></div>
      </div>''')

    # ---------------- 8. método
    s8 = secao("metodo", "8", "Método, limites e como reproduzir", "dados", f'''
      <div class="duas" style="--colunas:minmax(0,1fr) minmax(0,1fr)">
        <div><h3>Limites</h3><ul class="limites">
          <li>Instacart é um mercado dos EUA de 2017, com entrega agendada. A janela de espera existe lá, mas a taxa de volta rápida de um app
          brasileiro de delivery será outra; o que se transporta é o método e a forma do 80/20.</li>
          <li>A tese mede associação (quem voltou trouxe o que faltava). Quanto a oferta na espera captura só o teste A/B responde.</li>
          <li>O Hillstrom é um teste de e-mail, não de tela de app; serve para mostrar a leitura completa com sorteio verdadeiro.</li>
          <li>O intervalo entre pedidos vem cortado em 30 dias no Instacart: ciclos longos ficam subestimados.</li>
          <li>Não há preço no Instacart: o estudo fala em pedidos, corredores e itens, não em receita.</li></ul></div>
        <div><h3>Reproduzir</h3>
<pre class="codigo">uv sync
# dados públicos, ~720 MB
uv run python dados/baixar.py
# tese em DuckDB, ~30 s
uv run python analises/tese_instacart.py
uv run python analises/experimento_hillstrom.py
uv run python analises/desenho_teste_espera.py
uv run python readout/gerar_readout.py
# 23 testes e 10 defeitos plantados
uv run pytest
uv run python testes/sabotar.py</pre>
          <p class="nota">Validação na entrada: {num(base["itens_rejeitados_produto_desconhecido"])} itens com produto desconhecido e
          {num(base["itens_duplicados"])} duplicados em {num(base["itens_brutos"])} (Instacart); {num(exp["linhas_rejeitadas"])} linhas rejeitadas
          pelo esquema Pydantic no Hillstrom. Cada fórmula estatística é conferida contra statsmodels/scipy e por simulação (teste A/A com
          falso positivo perto de 5%, poder simulado perto de 80%, cobertura do IC perto de 95%).</p></div>
      </div>''')

    nav = "".join(f'<a href="#{i}"><span>{n}</span>{t}</a>' for i, n, t in [
        ("decisao", "1", "Recomendação"), ("tese", "2", "Tese"), ("oferta", "3", "Oferta"), ("desenho", "4", "Desenho do teste"),
        ("leitura", "5", "Leitura de teste real"), ("home", "6", "Home pós-pedido"), ("playbook", "7", "Playbook"), ("metodo", "8", "Método")])

    pagina = f'''<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cross-sell na espera do pedido · estudo de caso</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<style>{CSS}</style>
<!--DIREÇÃO{DIRECAO}-->
</head>
<body><div class="pagina"><nav class="indice" aria-label="Seções">{nav}</nav><main>{topo}{s1}{s2}{s3}{s4}{s5}{s6}{s7}{s8}
<footer>Gerado por <code>readout/gerar_readout.py</code> a partir de <code>saida/*.json</code> e <code>playbooks/*.yaml</code>.</footer></main></div></body></html>'''
    SAIDA_HTML.write_text(pagina, encoding="utf-8", newline="\n")
    print(f"gravado {SAIDA_HTML} ({len(pagina) / 1024:.0f} KB)")


CSS = """
[hidden]{display:none !important}
*{box-sizing:border-box}
body{margin:0;background:#f7f8f8;color:#1c2329;font:16px/1.55 'IBM Plex Sans',system-ui,sans-serif}
code,pre{font-family:'IBM Plex Mono',ui-monospace,monospace}
.n,.valor,dd,.funil-num,.barra-valor,.eixo,.matriz b,.consort b,.decisao-caixa b{font-variant-numeric:tabular-nums lining-nums}
.pagina{display:grid;grid-template-columns:200px minmax(0,1fr);gap:40px;max-width:1760px;margin:0 auto;padding:0 32px}
.indice{position:sticky;top:0;align-self:start;padding:36px 0;display:flex;flex-direction:column;gap:2px}
.indice a{color:#4a555d;text-decoration:none;padding:6px 8px;border-left:2px solid transparent;font-size:14px}
.indice a span{font-variant-numeric:tabular-nums;color:#8a949a;margin-right:10px}
.indice a:hover,.indice a:focus-visible{border-left-color:#1b6a9c;color:#1c2329;outline:none}
main{min-width:0;padding-bottom:64px}
.capa{padding:44px 0 28px;border-bottom:1px solid #1c2329}
.sobretitulo{margin:0 0 10px;font-size:13px;letter-spacing:.04em;text-transform:uppercase;color:#4a555d}
h1{font-size:40px;line-height:1.15;font-weight:600;margin:0 0 14px;max-width:24ch}
.linha-fina{font-size:18px;max-width:80ch;margin:0 0 28px;color:#2d363d}
.destaques{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0;margin:0 0 18px}
.destaques>div{padding:4px 20px 4px 0;border-left:1px solid #dde1e3;padding-left:18px}
.destaques>div:first-child{border-left:0;padding-left:0}
.destaques dd{margin:2px 0 4px;font-size:40px;font-weight:600;color:#1b6a9c;letter-spacing:-.01em}
.destaques dt{font-size:14px;color:#2d363d;order:2}
.destaques>div{display:flex;flex-direction:column}
.destaques>div dd{order:1}
.destaques>div p{order:3;margin:2px 0 0;font-size:13px;color:#5b666e}
.fonte{font-size:13px;color:#5b666e;margin:8px 0 0}
section{padding:36px 0 8px;border-bottom:1px solid #dde1e3}
.sec-topo{display:flex;align-items:baseline;gap:14px;margin-bottom:18px;flex-wrap:wrap}
.sec-num{font-size:15px;font-weight:600;color:#1b6a9c}
h2{font-size:26px;font-weight:600;margin:0;line-height:1.2}
.leitor{font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:#5b666e;border:1px solid #c9cfd2;padding:1px 8px;border-radius:3px}
h3{font-size:16px;font-weight:600;margin:6px 0 12px}
.duas{display:grid;grid-template-columns:var(--colunas,minmax(0,1fr) minmax(0,1fr));gap:48px;margin-bottom:24px}
.duas>*{--colunas:initial;min-width:0}
.nota{font-size:14px;color:#3b454c;max-width:78ch}
.nota.premissa{border-left:3px solid #b4462f;padding-left:10px}
.intro{max-width:90ch;font-size:16px;margin-top:0}
.decisoes{margin:0;padding-left:22px;max-width:110ch;display:grid;gap:12px}
.decisoes li{padding-left:6px}
.decisoes strong{font-weight:600}
.funil{display:grid;gap:10px;margin-bottom:12px}
.funil-linha{display:grid;grid-template-columns:minmax(0,15em) minmax(80px,1fr) 7.5em 9.5em;gap:12px;align-items:center;font-size:14px}
.funil-barra{height:14px;background:#eceff0;border-radius:2px;overflow:hidden}
.funil-barra span{display:block;height:100%;width:calc(var(--v)*100%);background:#1b6a9c;border-radius:0 4px 4px 0;min-width:3px}
.funil-num{text-align:right}.funil-taxa{color:#4a555d}
.tabela{border-collapse:collapse;width:100%;font-size:14px;margin-bottom:8px}
.tabela th{font-weight:500;text-align:left;color:#4a555d;border-bottom:1px solid #1c2329;padding:6px 10px 6px 0;vertical-align:bottom}
.tabela td{border-bottom:1px solid #dde1e3;padding:7px 10px 7px 0;vertical-align:top}
.tabela .n{text-align:right}
.tabela tr.destaque td{background:#e8f0f6;font-weight:500}
.idx{padding:0 4px}
.idx.alto{background:#e8f0f6;color:#14527a;border-radius:3px;font-weight:500}
.matriz{border-collapse:separate;border-spacing:4px;width:100%;font-size:14px}
.matriz caption{caption-side:bottom;text-align:left;font-size:13px;color:#4a555d;padding-top:8px}
.matriz th{font-weight:500;color:#4a555d;text-align:left;padding:4px;font-size:13px}
.matriz td{padding:10px;background:color-mix(in oklab,#1b6a9c calc(var(--i)*36%),#f1f3f4);border-radius:3px;vertical-align:top;color:#1c2329}
.matriz td b{display:block;font-weight:600;font-size:18px}
.matriz td small{display:block;font-size:12px;line-height:1.35;margin-top:2px}
.matriz td.elegivel{outline:2px solid #1c2329;outline-offset:-2px}
.matriz td.vazio{background:#f1f3f4;color:#8a949a}
.pares{display:grid;gap:18px;margin-bottom:12px}
.par-rotulo{font-size:14px;margin-bottom:6px}
.barra-linha{display:grid;grid-template-columns:minmax(60px,1fr) 4.5em 14em;gap:10px;align-items:center;font-size:13px;margin-bottom:4px}
.barra{display:block;height:14px;width:calc(var(--v)*100%);background:var(--c);border-radius:0 4px 4px 0;min-width:3px}
.barra-valor{text-align:right}.serie{color:#4a555d}
.hipotese{font-size:16px;margin-top:0;border-left:3px solid #1b6a9c;padding-left:12px}
.ficha{display:grid;grid-template-columns:7.5em 1fr;gap:8px 14px;font-size:14px;margin:0}
.ficha dt{color:#4a555d}.ficha dd{margin:0;font-family:'IBM Plex Sans',sans-serif}
.consort{display:grid;gap:10px;margin-bottom:8px;font-size:14px}
.consort .caixa{border:1px solid #1c2329;padding:10px 12px;background:#fff}
.consort .caixa small{display:block;color:#4a555d;font-size:12px}
.consort .meio-c{background:#f1f3f4;border-style:dashed}
.consort .braços{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.consort .braços b{display:block;font-weight:600;font-size:19px}
.decisao-caixa{border:1px solid #1c2329;padding:12px 14px;display:grid;grid-template-columns:auto 1fr;gap:4px 16px;align-items:baseline;background:#fff;max-width:640px}
.decisao-caixa span{font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:#4a555d;grid-column:1/-1}
.decisao-caixa b{font-size:24px;font-weight:600;color:#1b6a9c}
.decisao-caixa p{margin:0;font-size:14px}
.grafico{max-width:100%;height:auto;display:block;margin-bottom:6px}
.grafico .eixo{font-size:11px;fill:#5b666e}
.grafico .rotulo{font-size:13px;fill:#1c2329;font-family:'IBM Plex Sans',sans-serif}
.grafico .grupo{font-size:12px;fill:#5b666e;font-family:'IBM Plex Sans',sans-serif}
.grafico .rotulo-g{font-size:12px;fill:#1c2329;font-family:'IBM Plex Sans',sans-serif;font-weight:500}
.grafico .rotulo-c{font-size:12px;fill:#5b666e;font-family:'IBM Plex Sans',sans-serif}
.grafico .valor{font-size:12px;fill:#1c2329;font-family:'IBM Plex Sans',sans-serif}
.regras code{white-space:nowrap}
.escala{padding-left:20px;font-size:14px;display:grid;gap:4px}
.cheia{margin-bottom:24px}
.cheia .nota{max-width:120ch}
.codigo{white-space:pre-wrap;overflow-wrap:anywhere;background:#1c2329;color:#e9edef;padding:14px 16px;font-size:13px;line-height:1.5;overflow-x:auto;border-radius:3px;margin:0 0 12px}
.limites{padding-left:20px;font-size:14px;display:grid;gap:6px;max-width:78ch}
footer{font-size:13px;color:#5b666e;padding-top:20px}
a:focus-visible{outline:2px solid #1b6a9c;outline-offset:2px}
@media (max-width:1100px){
  .pagina{grid-template-columns:1fr;gap:0;padding:0 18px}
  .indice{position:static;flex-direction:row;flex-wrap:wrap;padding:16px 0 0;gap:4px 10px}
  .indice a{padding:8px 4px;min-height:44px;display:inline-flex;align-items:center}
  .duas{grid-template-columns:minmax(0,1fr);gap:24px}
  .destaques{grid-template-columns:1fr 1fr;gap:18px 0}
  .destaques>div:nth-child(3){border-left:0;padding-left:0}
  h1{font-size:30px}
  .funil-linha{grid-template-columns:1fr 6.5em;row-gap:4px}
  .funil-linha .funil-barra{grid-column:1/-1;grid-row:2}
  .funil-linha .funil-taxa{grid-column:1/-1}
  .barra-linha{grid-template-columns:minmax(40px,1fr) 4em;}
  .barra-linha .serie{grid-column:1/-1;margin-top:-4px}
  .tabela{display:block;overflow-x:auto}
  .consort .braços{grid-template-columns:1fr}
}
@media (min-width:1700px) and (min-height:900px){.pagina{zoom:1.1}}
"""

DIRECAO = __doc__.split("DIREÇÃO", 1)[1].replace("--", "—")

if __name__ == "__main__":
    main()
