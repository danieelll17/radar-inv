"""Garimpo: indicadores de todas as empresas da lista (liquidas.json) a partir da CVM e do Yahoo.

Rodar depois de carteira/baixar_dados.py (usa o mesmo cache .cache_cvm).
Saída: carteira/saida/garimpo.json, uma linha por empresa, com os números que só mudam
com balanço novo (preço teto, médias, itens 1 a 3 do checklist) e as marcas de dado suspeito.
A cotação de todo dia fica na planilha (GOOGLEFINANCE).
"""
import json
import statistics
import sys
import time
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CART = AQUI.parent
REPO = CART.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(CART))
import atualizar_dados as ad  # noqa: E402
import gerar  # noqa: E402
import gerar_bancos as gb  # noqa: E402

DY_DESEJADO = 0.06
# balanço com mais de ~7 meses de atraso (dois trimestres sem publicar) vira dado suspeito
_h = datetime.now()
LIMITE_BALANCO = f"{_h.year - (1 if _h.month <= 7 else 0)}-{((_h.month - 7 - 1) % 12) + 1:02d}-01"
CNPJ_MANUAL = {
    "BPAC11": "30.306.294/0001-45", "CMIN3": "08.902.291/0001-15", "CSNA3": "33.042.730/0001-04",
    "SAUD3": "58.119.199/0001-51", "SRNA3": "42.500.384/0001-51",
}
FORA = {"LIGT3"}
NOTA_MANUAL = {
    "SAUD3": "fusão com a Bradesco Saúde em 2026 distorce as médias de 5 anos",
    "AXIA3": "ex-Eletrobras: médias de 5 anos de antes da privatização",
    # Notas datadas: a rotina trimestral revisa cada uma e apaga quando deixar de valer.
    "VULC3": "emissão de ações em 2026 e dividendos extraordinários no fim de 2025: conta por ação e payout distorcidos (nota de 28/12/2026)",
    "EGIE3": "emissão de 274 milhões de ações para incorporar Jirau em 2026: conta por ação distorcida (nota de 28/12/2026)",
}  # holding em recuperação judicial
UNIT = {"ENGI11": 5, "TAEE11": 3, "ALUP11": 3, "BPAC11": 3, "SAPR11": 5, "KLBN11": 5, "SANB11": 2}
TIPO_BANCO = {"Bancos", "Seguros"}
SETOR_ALAVANCADO = ("Energia", "Saneamento", "Concessões")


def yahoo(ticker):
    for tentativa in range(4):
        try:
            r = gerar.yahoo(ticker)
            time.sleep(1.2)
            return r
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(10 * (tentativa + 1))
                continue
            raise
    raise RuntimeError("Yahoo recusou depois de 4 tentativas")


def classe(t):
    return "PN" if t[-1] in "456" else "ON"


def cor(v, bom, medio, maior=True):
    if v is None:
        return "sem dado"
    if maior:
        return "verde" if v >= bom else "amarelo" if v >= medio else "vermelho"
    return "verde" if v <= bom else "amarelo" if v <= medio else "vermelho"


def carregar(cnpjs, tabelas):
    ad.TABELAS = tabelas
    brutas = []
    for z in sorted(gerar.CACHE.glob("*.zip")):
        brutas += ad.linhas_da_empresa(z, cnpjs)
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
    maxv = {}
    for x in linhas:
        k = (x["CNPJ_CIA"], x["TABELA"], x["ARQ"], x["DT_REFER"])
        maxv[k] = max(maxv.get(k, 0), int(x.get("VERSAO") or 0))
    return [x for x in linhas if int(x.get("VERSAO") or 0) == maxv[(x["CNPJ_CIA"], x["TABELA"], x["ARQ"], x["DT_REFER"])]]


def empresa(at, mine):
    """Empresa comum (não financeira): mesma conta do gerar.py da carteira."""
    d = ad.montar({**at, "classe": classe(at["ticker"])}, mine)
    n = d["acoes_equivalentes_classe"]
    if d.get("acoes"):
        total = d["acoes"]["on"] + d["acoes"]["pn"]
        if not n:
            n = total
        if total and n and (total / n > 1.5 or 0.01 < total / n < 0.67):
            n = total
    n = n / UNIT.get(at["ticker"], 1)
    preco, precos, _ = yahoo(at["ticker"])
    ref_ano = int(d["referencia_12m"][:4])
    anual = [a for a in d["anual"] if a["ano"] <= ref_ano]
    ult5 = [a for a in anual if a["ano"] >= ref_ano - 5][-5:]
    pls, pvps, dys, pays = [], [], [], []
    for a in ult5:
        if a["lucro"] > 0:
            pays.append(min(a["dividendos_pagos"] / a["lucro"], 1.5))
        p = precos.get(f"{a['ano']}-12")
        if not p:
            continue
        lpa_a, vpa_a = a["lucro"] * 1000 / n, a["patrimonio"] * 1000 / n
        if lpa_a > 0:
            pls.append(p / lpa_a)
        if vpa_a > 0:
            pvps.append(p / vpa_a)
        dys.append(a["dividendos_pagos"] * 1000 / n / p)
    t, b = d["ultimos_12m"], d["balanco_atual"]
    q = gerar.trimestres(mine, d["anual"])
    if len(q) >= 4:
        t["lucro"] = sum(v for _, v in q[-4:])
    ebitda = t["ebit"] + t["depreciacao"]
    dl = b["divida_bruta"] - b["caixa"]
    return {
        "referencia": d["referencia_12m"], "preco_yahoo": preco, "acoes": n,
        "lucro_12m": t["lucro"], "lpa_12m": t["lucro"] * 1000 / n, "vpa": b["patrimonio"] * 1000 / n,
        "roe_12m": t["lucro"] / b["patrimonio"] if b["patrimonio"] else None,
        "dl_ebitda": dl / ebitda if ebitda > 0 else (None if dl > 0 else -1.0),
        "div_12m_por_acao": t["dividendos_pagos"] * 1000 / n,
        "pl_medio_5a": statistics.median(pls) if pls else None,
        "pvp_medio_5a": statistics.median(pvps) if pvps else None,
        "dy_medio_5a": statistics.mean(dys) if dys else None,
        "payout_mediana_5a": statistics.median(pays) if pays else None,
        "lucros_5a": [a["lucro"] for a in ult5],
        "ult_tri": q[-1][1] if q else None,
    }


def banco(at, M):
    """Bancos e seguradoras: mesma leitura do gerar_bancos.py."""
    def per(tab, arq, ini=None, fim=None, ref=None, ordem="ÚLTIMO"):
        return [x for x in M if x["TABELA"] == tab and x["ARQ"] == arq and x.get("ORDEM_EXERC", ordem) == ordem
                and (ini is None or x.get("DT_INI_EXERC") == ini) and (fim is None or x.get("DT_FIM_EXERC") == fim)
                and (ref is None or x["DT_REFER"] == ref)]
    anos = sorted({int(x["DT_REFER"][:4]) for x in M if x["ARQ"] == "DFP"})
    anual = {}
    for y in anos:
        r = f"{y}-12-31"
        anual[y] = {"lucro": gb.lucro_ctrl(per("DRE_con", "DFP", ini=f"{y}-01-01", fim=r, ref=r)),
                    "pl": gb.pl_ctrl(per("BPP_con", "DFP", ref=r)),
                    "div": gb.dividendos(per("DFC_MI_con", "DFP", ini=f"{y}-01-01", fim=r, ref=r))}
    tri, ytd9, divytd, dre_itr = {}, {}, {}, {}
    for x in sorted([x for x in M if x["TABELA"] == "DRE_con" and x["ARQ"] == "ITR"], key=lambda x: x["ORDEM_EXERC"] != "ÚLTIMO"):
        dre_itr.setdefault((x["DT_INI_EXERC"], x["DT_FIM_EXERC"]), {}).setdefault(x["DT_REFER"], []).append(x)
    for (ini, fim), porref in dre_itr.items():
        v = gb.lucro_ctrl(porref.get(fim) or next(iter(porref.values())))
        if v is None:
            continue
        if ini[5:] == "01-01" and fim[5:] == "09-30":
            ytd9[int(fim[:4])] = v
        if {"03-31": "01-01", "06-30": "04-01", "09-30": "07-01"}.get(fim[5:]) == ini[5:]:
            tri[fim] = v
    refs = sorted({x["DT_REFER"] for x in M if x["ARQ"] == "ITR"})
    for r in refs:
        divytd[r] = gb.dividendos(per("DFC_MI_con", "ITR", ini=f"{r[:4]}-01-01", fim=r, ref=r))
    for y, a in anual.items():
        if y in ytd9 and a["lucro"] is not None and ytd9[y] is not None:
            tri[f"{y}-12-31"] = a["lucro"] - ytd9[y]
    q = [(k, tri[k]) for k in sorted(tri)][-8:]
    ref = max(refs) if refs and max(refs) > f"{anos[-1]}-12-31" else f"{anos[-1]}-12-31"
    y = int(ref[:4])
    lucro12 = sum(v for _, v in q[-4:]) if len(q) >= 4 else anual[anos[-1]]["lucro"]
    pl_atual = gb.pl_ctrl(per("BPP_con", "ITR", ref=ref)) if ref[5:] != "12-31" else anual[y]["pl"]
    if ref[5:] != "12-31" and (y - 1) in anual:
        div12 = anual[y - 1]["div"] - divytd.get(f"{y-1}-{ref[5:]}", 0) + divytd.get(ref, 0)
    else:
        div12 = anual[min(y, anos[-1])]["div"]
    cap = sorted([x for x in M if x["TABELA"] == "composicao_capital"], key=lambda x: x["DT_REFER"])[-1]
    n = sum(ad.num(cap[k]) for k in ("QT_ACAO_ORDIN_CAP_INTEGR", "QT_ACAO_PREF_CAP_INTEGR")) - sum(ad.num(cap[k]) for k in ("QT_ACAO_ORDIN_TESOURO", "QT_ACAO_PREF_TESOURO"))
    if n < 1e8:
        n *= 1000
    n = n / UNIT.get(at["ticker"], 1)
    preco, precos, ydivs = yahoo(at["ticker"])
    ult5 = [a for a in sorted(anual) if y - 5 <= a <= y][-5:]
    pls, pvps, dys, pays = [], [], [], []
    for a in ult5:
        A = anual[a]
        if A["lucro"] and A["lucro"] > 0:
            pays.append(min(A["div"] / A["lucro"], 1.5))
        p = precos.get(f"{a}-12")
        if not p or A["lucro"] is None:
            continue
        if A["lucro"] > 0:
            pls.append(p / (A["lucro"] * 1000 / n))
        if A["pl"]:
            pvps.append(p / (A["pl"] * 1000 / n))
        dys.append(A["div"] * 1000 / n / p)
    return {
        "referencia": ref, "preco_yahoo": preco, "acoes": n, "lucro_12m": lucro12,
        "lpa_12m": lucro12 * 1000 / n, "vpa": pl_atual * 1000 / n if pl_atual else None,
        "roe_12m": lucro12 / pl_atual if pl_atual else None, "dl_ebitda": None,
        "div_12m_por_acao": div12 * 1000 / n,
        "pl_medio_5a": statistics.median(pls) if pls else None,
        "pvp_medio_5a": statistics.median(pvps) if pvps else None,
        "dy_medio_5a": statistics.mean(dys) if dys else None,
        "payout_mediana_5a": statistics.median(pays) if pays else None,
        "lucros_5a": [anual[a]["lucro"] for a in ult5 if anual[a]["lucro"] is not None],
        "ult_tri": q[-1][1] if q else None,
    }


def avaliar(at, r):
    """Preço teto, itens 1 a 3 do checklist e marcas de dado suspeito."""
    lucros = r["lucros_5a"]
    media = statistics.mean(lucros) if lucros else None
    vs = r["lucro_12m"] / media - 1 if media and media > 0 else None
    prej = sum(1 for v in lucros if v < 0)
    roe, lpa = r["roe_12m"], r["lpa_12m"]
    ruim = (lpa is not None and lpa <= 0) or prej >= 2 or (roe is not None and roe < 0.05) or (vs is not None and vs < -0.5)
    item1 = "vermelho" if ruim else "verde" if (prej == 0 and roe and roe >= 0.10 and (vs is None or vs >= -0.2)) else "amarelo"
    if at["setor"] in TIPO_BANCO:
        item2 = "sem dado"
    else:
        lev = at["setor"].startswith(SETOR_ALAVANCADO)
        item2 = cor(r["dl_ebitda"], 3.5 if lev else 2, 4.5 if lev else 3.5, maior=False)
    py, dym = r["payout_mediana_5a"], r["dy_medio_5a"]
    item3 = "sem dado" if py is None or dym is None else "verde" if py >= 0.40 and dym >= 0.05 else "amarelo" if py >= 0.25 and dym >= 0.03 else "vermelho"
    teto = lpa * min(py, 1.0) / DY_DESEJADO if lpa and lpa > 0 and py else None
    p = r["preco_yahoo"]
    suspeito = []
    if p and lpa and lpa > 0 and p / lpa > 100:
        suspeito.append(f"P/L de {p/lpa:.0f}")
    if p and r["div_12m_por_acao"] / p > 0.25:
        suspeito.append(f"dividend yield de {100*r['div_12m_por_acao']/p:.0f}%")
    if p and r["vpa"] and r["vpa"] > 0 and p / r["vpa"] > 30 and at["setor"] not in TIPO_BANCO | {"Planos de saúde e odonto"}:
        suspeito.append(f"P/VP de {p/r['vpa']:.0f}")
    if teto and p and teto / p > 2.5:
        suspeito.append(f"preço teto {teto/p:.1f} vezes a cotação: conferir lucro, ações e dividendos")
    if py and py > 1.0:
        suspeito.append(f"payout mediano de {100*py:.0f}%: dividendos extraordinários?")
    if r["referencia"] < LIMITE_BALANCO:
        suspeito.append(f"último balanço na CVM é de {r['referencia']}")
    if not r["pl_medio_5a"] and not r["pvp_medio_5a"]:
        suspeito.append("sem histórico de preço")
    if vs is not None and vs > 1.0:
        suspeito.append(f"lucro 12m {vs*100:.0f}% acima da média de 5 anos: pode ter efeito não recorrente")
    if at["ticker"] in NOTA_MANUAL:
        suspeito.append(NOTA_MANUAL[at["ticker"]])
    if r["ult_tri"] is not None and r["ult_tri"] < 0:
        suspeito.append("prejuízo no último trimestre")  # não é erro de dado, mas vai para revisão
    return {"lucro_vs_media_5a": vs, "anos_prejuizo": prej, "item1": item1, "item2": item2, "item3": item3,
            "preco_teto": teto, "suspeito": suspeito}


def main():
    liq = json.loads((AQUI / "liquidas.json").read_text())
    cand = {x["ticker"]: x for x in json.loads((AQUI / "candidatos.json").read_text())}
    ativos = []
    for t, emp, setor, _vol in liq:
        if t in FORA:
            continue
        cnpj = CNPJ_MANUAL.get(t) or (cand.get(t) or {}).get("cnpj")
        ativos.append({"ticker": t, "nome": emp, "setor": setor, "cnpj": cnpj})
    linhas = carregar({a["cnpj"] for a in ativos if a["cnpj"]},
                      ("DRE_con", "BPA_con", "BPP_con", "DFC_MI_con", "DRE_ind", "BPA_ind", "BPP_ind", "DFC_MI_ind", "composicao_capital"))
    saida, erros = [], []
    for at in ativos:
        mine = [dict(x) for x in linhas if x["CNPJ_CIA"] == at["cnpj"]]
        try:
            if not mine:
                raise RuntimeError("sem balanço na CVM")
            if at["setor"] in TIPO_BANCO:
                r = banco(at, mine)
            else:
                try:
                    r = empresa(at, mine)
                except Exception:
                    r = banco(at, mine)  # operadoras e holdings com balanço no formato de seguradora
                    r["dl_ebitda"] = None
            r.update(avaliar(at, r))
            saida.append({**at, **r})
            print(at["ticker"], r["referencia"], "teto", r["preco_teto"] and round(r["preco_teto"], 2), "preço", round(r["preco_yahoo"], 2),
                  r["item1"], r["item2"], r["item3"], r["suspeito"])
        except Exception as e:  # uma empresa com problema não derruba as outras
            erros.append({"ticker": at["ticker"], "nome": at["nome"], "setor": at["setor"], "erro": f"{type(e).__name__}: {e}"})
            print(at["ticker"], "ERRO", e)
    out = CART / "saida" / "garimpo.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"gerado_em": datetime.now(timezone.utc).isoformat(), "empresas": saida, "erros": erros},
                              ensure_ascii=False, indent=1, default=str))
    print(len(saida), "ok,", len(erros), "com erro")


if __name__ == "__main__":
    main()
