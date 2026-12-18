"""Radar de Investimentos, versão 2: dados reais da CVM e cotação do Yahoo Finance."""
import json
import math
import urllib.request
from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Radar de Investimentos", page_icon="📡", layout="wide")

PASTA_DADOS = Path(__file__).parent / "dados"
VERDE, LARANJA, VERMELHO, CINZA = "🟢", "🟠", "🔴", "⚪"
MARGEM_MINIMA = 0.20   # margem de segurança exigida sobre o preço teto
PL_CONSERVADOR = 8     # P/L usado no preço teto conservador
ANOS_CICLO = 5         # anos usados na média do ciclo


# ------------------------------------------------------------------ formatação
def br(v, casas=2):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return "—"
    s = f"{v:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def rs(v, casas=2):
    return "—" if v is None else f"R$ {br(v, casas)}"


def mi(v_mil):
    """Valor em R$ mil -> texto em milhões ou bilhões."""
    if v_mil is None:
        return "—"
    v = v_mil / 1000
    return f"R$ {br(v / 1000, 2)} bi" if abs(v) >= 1000 else f"R$ {br(v, 1)} mi"


def pct(v, casas=1):
    return "—" if v is None else f"{br(v * 100, casas)}%"


def div(a, b):
    try:
        return a / b if b else None
    except TypeError:
        return None


# ------------------------------------------------------------------ dados
@st.cache_data(ttl=3600)
def carregar():
    out = {}
    for p in sorted(PASTA_DADOS.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        out[d["ticker"]] = d
    return out


@st.cache_data(ttl=900)
def preco_ao_vivo(ticker):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}.SA?range=1d&interval=1d"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            meta = json.load(r)["chart"]["result"][0]["meta"]
        return meta["regularMarketPrice"], "agora (Yahoo Finance, até 15 min de atraso)"
    except Exception:
        return None, None


# ------------------------------------------------------------------ análise
def analisar(d, preco, dy_desejado):
    anual = d["anual"]
    t = d["ultimos_12m"]
    b = d["balanco_atual"]
    n = d["acoes_equivalentes_classe"]  # ações equivalentes à classe negociada
    ciclo = anual[-ANOS_CICLO:]

    lpa = t["lucro"] * 1000 / n
    vpa = b["patrimonio"] * 1000 / n
    lucro_medio = sorted(a["lucro"] for a in ciclo)[len(ciclo) // 2]  # mediana: menos afetada por anos de pico
    lpa_medio = lucro_medio * 1000 / n
    ebitda = t["ebit"] + t["depreciacao"]
    divida_liq = b["divida_bruta"] - b["caixa"]
    roes = [div(a["lucro"], a["patrimonio"]) for a in ciclo if a["patrimonio"]]
    roe_medio = sum(roes) / len(roes) if roes else None
    payouts = div(sum(a["dividendos_pagos"] for a in ciclo), sum(a["lucro"] for a in ciclo))
    payout_medio = min(payouts, 1.0) if payouts else None  # acima de 100% não se sustenta

    ind = {
        "preco": preco,
        "lpa": lpa,
        "vpa": vpa,
        "lpa_medio": lpa_medio,
        "pl": div(preco, lpa) if lpa > 0 else None,
        "pl_medio": div(preco, lpa_medio) if lpa_medio > 0 else None,
        "pvp": div(preco, vpa),
        "roe": div(t["lucro"], b["patrimonio"]),
        "roe_medio": roe_medio,
        "margem": div(t["lucro"], t["receita"]),
        "ebitda": ebitda,
        "divida_liq": divida_liq,
        "dl_ebitda": div(divida_liq, ebitda) if ebitda > 0 else None,
        "fcl": t["caixa_operacional"] - t["capex"],
        "lucro_vs_ciclo": div(t["lucro"], lucro_medio),
        "payout_medio": payout_medio,
    }

    # Preços teto: cada método com o lucro de hoje e com o lucro médio do ciclo
    def graham(l):
        return math.sqrt(22.5 * l * vpa) if l > 0 and vpa > 0 else None

    def projetivo(l):
        return l * payout_medio / (dy_desejado / 100) if l > 0 and payout_medio else None

    metodos = [
        ("Graham", graham(lpa), graham(lpa_medio), "√(22,5 × LPA × VPA)"),
        (f"P/L de {PL_CONSERVADOR}x", lpa * PL_CONSERVADOR if lpa > 0 else None, lpa_medio * PL_CONSERVADOR if lpa_medio > 0 else None, f"LPA × {PL_CONSERVADOR}"),
        (f"Projetivo (yield {dy_desejado}%)", projetivo(lpa), projetivo(lpa_medio), f"LPA × payout médio ({pct(payout_medio, 0)}) ÷ {dy_desejado}%"),
    ]
    tetos = []
    for nome, atual, medio, formula in metodos:
        tetos.append({
            "Método": nome,
            "Fórmula": formula,
            "Teto com lucro atual": atual,
            "Margem (lucro atual)": div(atual - preco, atual) if atual else None,
            "Teto com lucro típico do ciclo": medio,
            "Margem (lucro típico)": div(medio - preco, medio) if medio else None,
        })

    # Alertas de lucro fora do normal
    alertas = []
    ir_ef = div(-t["ir"], t["lucro_antes_ir"])
    if ir_ef is not None and t["lucro_antes_ir"] > 0 and (ir_ef < 0.15 or ir_ef > 0.45):
        alertas.append(f"Imposto de renda de {pct(ir_ef, 0)} sobre o lucro nos últimos 12 meses, fora do normal (cerca de 25% a 34%). Pode haver efeito não recorrente: conferir o release.")
    if t["ebit"] > 0 and div(t["outras_receitas_oper"], t["ebit"]) and div(t["outras_receitas_oper"], t["ebit"]) > 0.30:
        alertas.append("Outras receitas operacionais pesam mais de 30% do lucro operacional. Pode ser ganho de uma vez só: conferir o release.")
    if len(anual) >= 2:
        a1, a0 = anual[-1], anual[-2]
        cres_l, cres_r = div(a1["lucro"] - a0["lucro"], abs(a0["lucro"])), div(a1["receita"] - a0["receita"], a0["receita"])
        if cres_l is not None and cres_r is not None and cres_l > cres_r + 0.5:
            alertas.append(f"Em {a1['ano']} o lucro subiu {pct(cres_l, 0)} e a receita só {pct(cres_r, 0)}. Pode haver efeito não recorrente.")
    if t.get("lucro_ultimo_trimestre") is not None and t["lucro_ultimo_trimestre"] < 0:
        alertas.append(f"O último trimestre ({d['referencia_12m']}) teve prejuízo de {mi(-t['lucro_ultimo_trimestre'])}.")

    # Checklist
    lucros_pos = all(a["lucro"] > 0 for a in ciclo)
    bom_roe = roe_medio is not None and roe_medio >= 0.12
    c1 = VERDE if lucros_pos and bom_roe else LARANJA if (lucros_pos or bom_roe) else VERMELHO
    if ind["dl_ebitda"] is None:
        c2 = VERMELHO if ebitda <= 0 else VERDE
    else:
        c2 = VERDE if ind["dl_ebitda"] <= 2 else LARANJA if ind["dl_ebitda"] <= 3 else VERMELHO
    ok_atual = any(x["Margem (lucro atual)"] is not None and x["Margem (lucro atual)"] >= MARGEM_MINIMA for x in tetos)
    ok_medio = any(x["Margem (lucro típico)"] is not None and x["Margem (lucro típico)"] >= MARGEM_MINIMA for x in tetos)
    c5 = VERDE if ok_atual and ok_medio else LARANJA if ok_medio else VERMELHO

    preco_hist = [h["fechamento"] for h in d["mercado"]["historico_mensal"]]
    var_12m = div(preco - preco_hist[-13], preco_hist[-13]) if len(preco_hist) >= 13 else None

    checklist = [
        (1, "O negócio é bom há anos", c1,
         f"Lucro positivo em {sum(a['lucro'] > 0 for a in ciclo)} dos últimos {len(ciclo)} anos; ROE médio de {pct(roe_medio, 0)} (regra: 12% ou mais)."),
        (2, "O balanço aguenta uma crise", c2,
         f"Dívida líquida de {mi(divida_liq)}, {br(ind['dl_ebitda'], 2)}x o EBITDA de 12 meses (verde até 2x, laranja até 3x)."
         if ind["dl_ebitda"] is not None else f"Dívida líquida de {mi(divida_liq)}."),
        (3, "A gestão trata bem o acionista", CINZA,
         f"Sua avaliação. Fatos: {mi(t['dividendos_pagos'])} em dividendos e {mi(t['recompra'])} em recompra de ações nos últimos 12 meses; "
         f"a empresa distribuiu em média {pct(payouts, 0)} do lucro nos últimos {len(ciclo)} anos."),
        (4, "O motivo da queda é passageiro", CINZA,
         f"Sua avaliação. Fatos: ação {pct(var_12m, 0)} em 12 meses; lucro de 12 meses é {pct(ind['lucro_vs_ciclo'], 0)} do lucro típico do ciclo"
         + (f"; último trimestre com {'prejuízo' if t['lucro_ultimo_trimestre'] < 0 else 'lucro'} de {mi(abs(t['lucro_ultimo_trimestre']))}." if t.get("lucro_ultimo_trimestre") is not None else ".")),
        (5, "O preço tem margem de segurança", c5,
         "Barata com o lucro atual e com o lucro típico do ciclo." if c5 == VERDE else
         "Barata só se o lucro voltar ao nível típico do ciclo; com o lucro de hoje, não." if c5 == LARANJA else
         "Não há margem de 20% em nenhum preço teto."),
    ]
    auto = [c1, c2, c5]
    geral = VERMELHO if VERMELHO in auto else VERDE if all(c == VERDE for c in auto) else LARANJA
    return ind, tetos, alertas, checklist, geral, var_12m


TEXTO_GERAL = {
    VERDE: "Passa no filtro: negócio bom, balanço folgado e preço com margem.",
    LARANJA: "Atenção: passa em parte do filtro. Veja abaixo o que falta.",
    VERMELHO: "Não passa no filtro hoje.",
}

# ------------------------------------------------------------------ tela
dados = carregar()
if not dados:
    st.error("Nenhum dado encontrado na pasta dados/. Rode atualizar_dados.py.")
    st.stop()

st.title("📡 Radar de Investimentos")
st.caption("Balanços oficiais da CVM e cotação do Yahoo Finance. Ferramenta de análise, não recomendação de compra.")

dy = st.radio("Dividend yield desejado (preço teto projetivo)", [6, 8, 10], index=0, horizontal=True, format_func=lambda x: f"{x}%")

# Lista de ações acompanhadas
linhas, analises = [], {}
for tk, d in dados.items():
    p_vivo, origem = preco_ao_vivo(tk)
    preco = p_vivo or d["mercado"]["preco"]
    origem = origem or f"fechamento de {d['mercado']['data_preco']} (cotação ao vivo indisponível)"
    res = analisar(d, preco, dy)
    analises[tk] = (d, preco, origem, res)
    ind, tetos, alertas, checklist, geral, var_12m = res
    linhas.append({
        "Situação": geral,
        "Ação": tk,
        "Empresa": d["nome"],
        "Cotação": rs(preco),
        "P/L (12m)": br(ind["pl"], 1) + "x" if ind["pl"] else "prejuízo",
        "P/VP": br(ind["pvp"], 2),
        "Alertas": len(alertas),
    })

st.subheader("Ações acompanhadas")
st.dataframe(pd.DataFrame(linhas), hide_index=True, width="stretch")

tk = st.selectbox("Abrir relatório de", list(analises), format_func=lambda x: f"{x} · {dados[x]['nome']}")
d, preco, origem, (ind, tetos, alertas, checklist, geral, var_12m) = analises[tk]

st.divider()
st.header(f"{geral} {tk} · {d['nome']}")
st.caption(f"{d['setor']} · balanço até {d['referencia_12m']} · cotação: {origem} · dados atualizados em {d['atualizado_em']}")
st.markdown(f"**{TEXTO_GERAL[geral]}**")

# Checklist
st.subheader("Checklist do investidor")
st.caption("Na ordem de importância. ⚪ = item que depende da sua avaliação; o app mostra os fatos.")
for num_, item, cor, porque in checklist:
    st.markdown(f"{cor} **{num_}. {item}**  \n{porque}")

if alertas:
    st.subheader("⚠️ Alertas")
    for a in alertas:
        st.warning(a)

# Indicadores
st.subheader("Indicadores")
c = st.columns(3)
c[0].metric("Cotação", rs(preco), pct(var_12m, 0) + " em 12 meses" if var_12m is not None else None)
c[1].metric("P/L (lucro de 12 meses)", br(ind["pl"], 1) + "x" if ind["pl"] else "prejuízo")
c[2].metric("P/L (lucro típico do ciclo)", br(ind["pl_medio"], 1) + "x" if ind["pl_medio"] else "—")
c = st.columns(3)
c[0].metric("P/VP", br(ind["pvp"], 2))
c[1].metric("ROE 12 meses", pct(ind["roe"]), f"média de {ANOS_CICLO} anos {pct(ind['roe_medio'], 0)}", delta_color="off")
c[2].metric("Dívida líquida / EBITDA", br(ind["dl_ebitda"], 2) + "x" if ind["dl_ebitda"] is not None else "—")
c = st.columns(3)
c[0].metric("Margem líquida 12 meses", pct(ind["margem"]))
c[1].metric("Fluxo de caixa livre 12 meses", mi(ind["fcl"]))
c[2].metric("Lucro por ação (12m / típico)", f"{rs(ind['lpa'])} / {rs(ind['lpa_medio'])}")

# Ciclo
st.subheader("Ciclo do lucro")
serie = pd.DataFrame(
    [{"Período": str(a["ano"]), "Lucro (R$ mi)": a["lucro"] / 1000} for a in d["anual"]]
    + [{"Período": f"12m até {d['referencia_12m'][:7]}", "Lucro (R$ mi)": d["ultimos_12m"]["lucro"] / 1000}]
).set_index("Período")
st.bar_chart(serie)
st.caption(
    f"Lucro dos últimos 12 meses: {mi(d['ultimos_12m']['lucro'])}, ou {pct(ind['lucro_vs_ciclo'], 0)} do lucro típico do ciclo "
    f"({mi(ind['lpa_medio'] * d['acoes_equivalentes_classe'] / 1000)}, a mediana dos últimos {ANOS_CICLO} anos; a mediana ignora os anos de pico). "
    "Em empresa cíclica, o preço teto muda muito conforme o lucro usado."
)

# Preço teto
st.subheader("Preço teto")
tab = pd.DataFrame(tetos)
for col in ("Teto com lucro atual", "Teto com lucro típico do ciclo"):
    tab[col] = tab[col].map(lambda v: rs(v) if v else "não se aplica")
for col in ("Margem (lucro atual)", "Margem (lucro típico)"):
    tab[col] = tab[col].map(lambda v: (VERDE if v >= MARGEM_MINIMA else LARANJA if v >= 0 else VERMELHO) + " " + pct(v, 0) if v is not None else "—")
st.dataframe(tab, hide_index=True, width="stretch")
st.caption(
    f"Margem = quanto a cotação ({rs(preco)}) está abaixo do teto; o filtro pede pelo menos {pct(MARGEM_MINIMA, 0)}. "
    "As fórmulas servem para filtrar, não dizem o preço certo. O projetivo supõe que a empresa mantenha o payout médio dos últimos anos."
)

st.subheader("Cotação mensal")
hist = pd.DataFrame(d["mercado"]["historico_mensal"])
if not hist.empty:
    st.line_chart(hist.set_index("data")["fechamento"])

with st.expander("Dados usados e fontes"):
    tabela = pd.DataFrame(d["anual"])[["ano", "receita", "ebit", "lucro", "dividendos_pagos", "capex", "caixa", "divida_bruta", "patrimonio"]]
    tabela.columns = ["Ano", "Receita", "EBIT", "Lucro", "Dividendos pagos", "Investimentos", "Caixa", "Dívida bruta", "Patrimônio"]
    st.dataframe(tabela.set_index("Ano").map(mi), width="stretch")
    st.markdown(
        f"Fonte: {d['fonte']}. Valores consolidados, lucro dos acionistas controladores. "
        f"Lucro e patrimônio por ação calculados com {br(d['acoes_equivalentes_classe'] / 1e6, 1)} milhões de ações equivalentes à classe {d['classe']} "
        "(lucro do último ano ÷ lucro por ação oficial da classe)."
    )
