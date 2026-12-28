# Cross-sell na espera do pedido: da tese ao playbook

Estudo de caso de growth em app de delivery de mercado: achar com dado real uma tese de cross-sell na jornada de espera
(pedido feito, ainda não entregue) e na home pós-pedido, desenhar o teste A/B que a validaria, mostrar a leitura completa
de um experimento randomizado real e deixar a regra num playbook que o negócio lê e o sistema executa.

**Readout:** [`readout/index.html`](readout/index.html) (abre direto no navegador).

## O que os dados mostram

Instacart Market Basket Analysis (2017): 3,3 milhões de pedidos de mercado, 206 mil clientes, 33,8 milhões de itens.

| Achado | Número |
|---|---|
| Pedidos seguintes que chegam em até 1 dia (volta rápida) | 6,7% (210.289 de 3.139.874) |
| Voltas rápidas com um corredor que o cliente já tinha comprado 2+ vezes e não estava no 1º pedido | 65% |
| Fatia dos pedidos do cliente semanal com 4+ pedidos (o critério de elegibilidade) | 30%, com 74% das voltas rápidas previsíveis |
| Oferta "3 corredores habituais fora do carrinho": voltas rápidas acertadas | 57,4%, contra 41,5% oferecendo os mais vendidos |
| Corredores que concentram 80% do esquecido previsível | 43 de 134 |

Hillstrom/MineThatData (2008): 64 mil clientes de varejo sorteados entre e-mail de linha masculina, feminina e nenhum.

| Achado | Número |
|---|---|
| Validade do sorteio | SRM p = 0,90; maior diferença padronizada 0,014 |
| Visita: e-mail masculino contra controle | 10,62% → 18,28% (+72%, IC +64% a +81%) |
| Efeito absoluto por subgrupo | +6,9 a +9,0 p.p. em todos, com lift relativo de +48% a +96% |
| Modelo de uplift (T-learner) fora da amostra | Qini −0,024: nenhum grupo melhor que outro; decisão = escalar para todos |

Desenho do teste da espera: linha de base de 13,6% de volta rápida entre elegíveis; sortear por cliente custa 2,57× a
amostra (medido pelo método delta e conferido por bootstrap); CUPED com o histórico do cliente tira 9,9% da variância;
22.193 pedidos por braço para detectar queda de 10%.

## Estrutura

| Pasta | O que tem |
|---|---|
| `cross_sell/estatistica.py` | Motor de experimento: tamanho de amostra, MDE, duração, SRM, proporções, Welch, CUPED, Holm/BH, regra de decisão |
| `cross_sell/playbook.py` | Playbook como código: esquema Pydantic do YAML, `avaliar` (elegibilidade com motivo de recusa) e `ofertar` |
| `playbooks/*.yaml` | Playbooks da espera e da home pós-pedido: hipótese, elegibilidade com o porquê, oferta, métricas, desenho, decisão, escala |
| `analises/tese_instacart.py` | A tese em SQL (DuckDB): volta rápida, esquecido previsível, 80/20, segmentos, backtest, ciclo de recompra |
| `analises/experimento_hillstrom.py` | Leitura de teste real: validação, SRM, equilíbrio, efeitos, CUPAC, subgrupos, uplift e árvore de elegibilidade |
| `analises/desenho_teste_espera.py` | Amostra e duração por MDE, efeito de desenho do sorteio por cliente, CUPED |
| `readout/gerar_readout.py` | Gera o HTML a partir de `saida/*.json` e dos YAML; nenhum número digitado |
| `testes/` | 23 testes (fórmulas contra statsmodels/scipy, Monte Carlo, motor × SQL nos dados reais), sabotagem e bootstrap |

## Reproduzir

```
uv sync
uv run python dados/baixar.py                 # ~720 MB, só na primeira vez
uv run python analises/tese_instacart.py      # ~30 s
uv run python analises/experimento_hillstrom.py
uv run python analises/desenho_teste_espera.py
uv run python readout/gerar_readout.py
uv run pytest                                 # 23 testes
uv run python testes/sabotar.py               # 10 defeitos plantados: todos têm de ser pegos
uv run python testes/conferir_efeito_de_desenho.py
```

## Limites

- Instacart é um mercado dos EUA de 2017 com entrega agendada; a taxa de volta rápida de um app brasileiro será outra.
  O que se transporta é o método e a forma do 80/20.
- A tese mede associação. Quanto a oferta na espera captura, só o teste A/B responde.
- O Hillstrom é teste de e-mail, usado para mostrar a leitura com sorteio verdadeiro.
- O Instacart corta o intervalo entre pedidos em 30 dias (ciclos longos subestimados) e não tem preço.

Dados: [Instacart Market Basket Analysis](https://www.kaggle.com/c/instacart-market-basket-analysis) (espelho público no
Hugging Face, `attik/Instacart-Market-Basket-Analysis`) e [MineThatData E-Mail Analytics Challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html).
Nenhum dado de empresa em que o autor trabalhou.

## Licença

Código sob licença [MIT](LICENSE).
