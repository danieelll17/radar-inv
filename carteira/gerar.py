"""Gera os indicadores das empresas da carteira (sem bancos) a partir da CVM e do Yahoo Finance."""
from pathlib import Path as _P
_AQUI = _P(__file__).resolve().parent
_REPO = _AQUI.parent
(_AQUI / "saida").mkdir(exist_ok=True)

import json
import sys
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(_REPO))
import atualizar_dados as ad  # noqa: E402

ATIVOS = [
    {"ticker": "VALE3", "nome": "Vale", "setor": "Mineração", "cnpj": "33.592.510/0001-54", "classe": "ON"},
    {"ticker": "TAEE4", "nome": "Taesa", "setor": "Energia (transmissão)", "cnpj": "07.859.971/0001-30", "classe": "PN"},
    {"ticker": "SAPR4", "nome": "Sanepar", "setor": "Saneamento", "cnpj": "76.484.013/0001-45", "classe": "PN"},
    {"ticker": "CPFE3", "nome": "CPFL Energia", "setor": "Energia (distribuição)", "cnpj": "02.429.144/0001-93", "classe": "ON"},
    {"ticker": "UNIP3", "nome": "Unipar", "setor": "Químico", "cnpj": "33.958.695/0001-78", "classe": "ON"},
    {"ticker": "WEGE3", "nome": "WEG", "setor": "Bens de capital", "cnpj": "84.429.695/0001-11", "classe": "ON"},
    {"ticker": "KLBN4", "nome": "Klabin", "setor": "Papel e celulose", "cnpj": "89.637.490/0001-45", "classe": "PN"},
    {"ticker": "KLBN3", "nome": "Klabin", "setor": "Papel e celulose", "cnpj": "89.637.490/0001-45", "classe": "ON"},
    {"ticker": "PETR4", "nome": "Petrobras", "setor": "Petróleo", "cnpj": "33.000.167/0001-01", "classe": "PN"},
    {"ticker": "SBSP3", "nome": "Sabesp", "setor": "Saneamento", "cnpj": "43.776.517/0001-80", "classe": "ON"},
    {"ticker": "CMIG4", "nome": "Cemig", "setor": "Energia (integrada)", "cnpj": "17.155.730/0001-64", "classe": "PN"},
]
CACHE = _REPO / ".cache_cvm"
UA = {"User-Agent": "Mozilla/5.0"}


def yahoo(ticker):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}.SA?range=6y&interval=1mo&events=div"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        j = json.load(r)["chart"]["result"][0]
    precos = {}
    for t, c in zip(j["timestamp"], j["indicators"]["quote"][0]["close"]):
        if c is not None:
            precos[datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m")] = c
    divs = [(datetime.fromtimestamp(int(k), tz=timezone.utc), v["amount"]) for k, v in j.get("events", {}).get("dividends", {}).items()]
    return j["meta"]["regularMarketPrice"], precos, sorted(divs)


def trimestres(linhas, anual):
    """Lucro dos acionistas controladores por trimestre (R$ mil)."""
    tri, ytd9 = {}, {}
    vals = {}
    for x in linhas:
        if x["TABELA"] != "DRE_con" or x["ARQ"] != "ITR" or x["CD_CONTA"] not in ("3.11.01", "3.11"):
            continue
        vals.setdefault((x["DT_INI_EXERC"], x["DT_FIM_EXERC"]), {})[x["CD_CONTA"]] = ad.num(x["VL_CONTA"])
    for (ini, fim), cv in vals.items():
        v = cv.get("3.11.01") or cv.get("3.11", 0.0)
        if fim[5:] == "09-30" and ini[5:] == "01-01":
            ytd9[fim[:4]] = v
        mes_ini = {"03-31": "01-01", "06-30": "04-01", "09-30": "07-01"}.get(fim[5:])
        if mes_ini and ini[5:] == mes_ini:
            tri[fim] = v
    for a in anual:
        y = str(a["ano"])
        if y in ytd9:
            tri[f"{y}-12-31"] = a["lucro"] - ytd9[y]
    chaves = sorted(tri)[-8:]
    return [(k, tri[k]) for k in chaves]


def main():
    zips = sorted(CACHE.glob("*.zip"))
    cnpjs = {a["cnpj"] for a in ATIVOS}
    ad.TABELAS = ("DRE_con", "BPA_con", "BPP_con", "DFC_MI_con", "DRE_ind", "BPA_ind", "BPP_ind", "DFC_MI_ind", "composicao_capital")
    brutas = []
    for z in zips:
        brutas += ad.linhas_da_empresa(z, cnpjs)
    # usa o consolidado; se a empresa não publica consolidado, usa o individual
    linhas = []
    for c in cnpjs:
        da = [x for x in brutas if x["CNPJ_CIA"] == c]
        tem_con = any(x["TABELA"] == "DRE_con" for x in da)
        for x in da:
            if x["TABELA"].endswith("_ind"):
                if tem_con:
                    continue
                x["TABELA"] = x["TABELA"].replace("_ind", "_con")
            linhas.append(x)
    # mantém só a versão mais recente de cada demonstração
    maxv = {}
    for x in linhas:
        k = (x["CNPJ_CIA"], x["TABELA"], x["ARQ"], x["DT_REFER"])
        maxv[k] = max(maxv.get(k, 0), int(x.get("VERSAO") or 0))
    linhas = [x for x in linhas if int(x.get("VERSAO") or 0) == maxv[(x["CNPJ_CIA"], x["TABELA"], x["ARQ"], x["DT_REFER"])]]
    hoje = datetime.now(timezone.utc)
    saida = []
    for at in ATIVOS:
        mine = [dict(x) for x in linhas if x["CNPJ_CIA"] == at["cnpj"]]
        d = ad.montar(at, mine)
        n = d["acoes_equivalentes_classe"]
        if d.get("acoes"):
            total = d["acoes"]["on"] + d["acoes"]["pn"]
            if total and (total / n > 1.5 or 0.01 < total / n < 0.67):  # desdobramento ou grupamento depois do último balanço anual
                print("  ajuste de quantidade de ações", at["ticker"], round(n / 1e6), "->", round(total / 1e6))
                n = total
        preco, precos, divs = yahoo(at["ticker"])
        anual = [a for a in d["anual"] if a["ano"] <= int(d["referencia_12m"][:4])]
        ult5 = [a for a in anual if a["ano"] >= int(d["referencia_12m"][:4]) - 5][-5:]
        pls, pvps, dys = [], [], []
        # anos de dividendos extraordinários, fora da média de dividendos e do payout
        ult5_div = ult5
        for a in ult5:
            p = precos.get(f"{a['ano']}-12")
            if not p:
                continue
            lpa_a, vpa_a = a["lucro"] * 1000 / n, a["patrimonio"] * 1000 / n
            if lpa_a > 0:
                pls.append(p / lpa_a)
            if vpa_a > 0:
                pvps.append(p / vpa_a)
            if a in ult5_div:
                dys.append(a["dividendos_pagos"] * 1000 / n / p)
        t, b = d["ultimos_12m"], d["balanco_atual"]
        q = trimestres(mine, d["anual"])
        if len(q) >= 4:  # lucro de 12 meses = soma dos 4 últimos trimestres
            t["lucro"] = sum(v for _, v in q[-4:])
        div12 = t["dividendos_pagos"] * 1000 / n
        ebitda = t["ebit"] + t["depreciacao"]
        payout = ad.num(sum(a["dividendos_pagos"] for a in ult5_div)) / sum(a["lucro"] for a in ult5_div) if sum(a["lucro"] for a in ult5_div) > 0 else None
        # alertas
        alertas = []
        ir_ef = -t["ir"] / t["lucro_antes_ir"] if t["lucro_antes_ir"] > 0 else None
        if ir_ef is not None and (ir_ef < 0.15 or ir_ef > 0.45):
            alertas.append(f"Imposto de {ir_ef*100:.0f}% sobre o lucro em 12 meses: pode haver efeito não recorrente")
        if q and q[-1][1] < 0:
            alertas.append("Prejuízo no último trimestre")
        saida.append({
            **{k: at[k] for k in ("ticker", "nome", "setor", "classe")},
            "referencia": d["referencia_12m"],
            "preco_yahoo": preco,
            "lucro_12m": t["lucro"],
            "lpa_12m": t["lucro"] * 1000 / n,
            "vpa": b["patrimonio"] * 1000 / n,
            "roe_12m": t["lucro"] / b["patrimonio"] if b["patrimonio"] else None,
            "divida_liquida": b["divida_bruta"] - b["caixa"],
            "ebitda_12m": ebitda,
            "dl_ebitda": (b["divida_bruta"] - b["caixa"]) / ebitda if ebitda > 0 else None,
            "pl_medio_5a": sum(pls) / len(pls) if pls else None,
            "pvp_medio_5a": sum(pvps) / len(pvps) if pvps else None,
            "dy_medio_5a": sum(dys) / len(dys) if dys else None,
            "anos_media": [a["ano"] for a in ult5],
            "div_12m_por_acao": div12,
            "payout_5a": min(payout, 1.0) if payout else None,
            "lucro_trimestral": q,
            "lucro_anual": [(a["ano"], a["lucro"]) for a in anual],
            "alertas": alertas,
            "acoes_equiv": n,
        })
        print(at["ticker"], "ok", d["referencia_12m"], round(t["lucro"]), round(preco, 2))
    (_AQUI / "saida" / "empresas.json").write_text(json.dumps(saida, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
