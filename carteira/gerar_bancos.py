"""Indicadores de bancos, seguradoras e holdings (CVM + Yahoo). Valores em R$ mil."""
from pathlib import Path as _P
_AQUI = _P(__file__).resolve().parent
_REPO = _AQUI.parent
(_AQUI / "saida").mkdir(exist_ok=True)

import json, sys, re
from pathlib import Path
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_AQUI))
import atualizar_dados as ad  # noqa
from gerar import yahoo, CACHE  # noqa

ATIVOS = [
    {"ticker": "BBAS3", "nome": "Banco do Brasil", "setor": "Banco", "cnpj": "00.000.000/0001-91"},
    {"ticker": "ITUB4", "nome": "Itaú Unibanco", "setor": "Banco", "cnpj": "60.872.504/0001-23"},
    {"ticker": "BBDC4", "nome": "Bradesco", "setor": "Banco", "cnpj": "60.746.948/0001-12"},
    {"ticker": "BBSE3", "nome": "BB Seguridade", "setor": "Seguros", "cnpj": "17.344.597/0001-94"},
    {"ticker": "ITSA4", "nome": "Itaúsa", "setor": "Holding (Itaú)", "cnpj": "61.532.644/0001-15"},
]
num = ad.num


def norm(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def lucro_ctrl(rows):
    """Lucro dos controladores numa demonstração (lista de linhas DRE de um período)."""
    for x in rows:
        d = norm(x["DS_CONTA"])
        if "atribuido" in d and "controladora" in d and "nao" not in d and num(x["VL_CONTA"]) != 0:
            return num(x["VL_CONTA"])
    for x in rows:
        d = norm(x["DS_CONTA"])
        if x["CD_CONTA"].count(".") == 1 and ("lucro" in d or "resultado" in d) and "consolidado do periodo" in d:
            return num(x["VL_CONTA"])
    return None


def pl_ctrl(rows):
    tot = nc = None
    for x in rows:
        d = norm(x["DS_CONTA"])
        if x["CD_CONTA"].count(".") == 1 and "patrimonio liquido" in d:
            tot = num(x["VL_CONTA"])
        if x["CD_CONTA"].count(".") == 2 and "nao controlador" in d:
            nc = num(x["VL_CONTA"])
    return None if tot is None else tot - (nc or 0)


def dividendos(rows):
    s = 0.0
    for x in rows:
        d = norm(x["DS_CONTA"])
        if ("dividend" in d or "juros sobre (o )capital" in d or "juros sobre capital" in d or "jcp" in d) and "recebid" not in d and "nao controlador" not in d:
            if x["CD_CONTA"].startswith("6.03") or x["CD_CONTA"].count(".") >= 2:
                v = num(x["VL_CONTA"])
                if v < 0:
                    s += -v
    return s


def main():
    cnpjs = {a["cnpj"] for a in ATIVOS}
    ad.TABELAS = ("DRE_con", "BPP_con", "DFC_MI_con", "composicao_capital")
    L = []
    for z in sorted(CACHE.glob("*.zip")):
        L += ad.linhas_da_empresa(z, cnpjs)
    maxv = {}
    for x in L:
        k = (x["CNPJ_CIA"], x["TABELA"], x["ARQ"], x["DT_REFER"])
        maxv[k] = max(maxv.get(k, 0), int(x.get("VERSAO") or 0))
    L = [x for x in L if int(x.get("VERSAO") or 0) == maxv[(x["CNPJ_CIA"], x["TABELA"], x["ARQ"], x["DT_REFER"])]]
    out = []
    for at in ATIVOS:
        M = [x for x in L if x["CNPJ_CIA"] == at["cnpj"]]
        def per(tab, arq, ini=None, fim=None, ref=None, ordem="ÚLTIMO"):
            return [x for x in M if x["TABELA"] == tab and x["ARQ"] == arq and x.get("ORDEM_EXERC", ordem) == ordem
                    and (ini is None or x.get("DT_INI_EXERC") == ini) and (fim is None or x.get("DT_FIM_EXERC") == fim)
                    and (ref is None or x["DT_REFER"] == ref)]
        anos = sorted({int(x["DT_REFER"][:4]) for x in M if x["ARQ"] == "DFP"})
        anual = {}
        for y in anos:
            r = f"{y}-12-31"
            anual[y] = {"lucro": lucro_ctrl(per("DRE_con", "DFP", ini=f"{y}-01-01", fim=r, ref=r)),
                        "pl": pl_ctrl(per("BPP_con", "DFP", ref=r)),
                        "div": dividendos(per("DFC_MI_con", "DFP", ini=f"{y}-01-01", fim=r, ref=r))}
        # trimestres
        tri, ytd9, divytd = {}, {}, {}
        dre_itr = {}
        for x in sorted([x for x in M if x["TABELA"] == "DRE_con" and x["ARQ"] == "ITR"], key=lambda x: x["ORDEM_EXERC"] != "ÚLTIMO"):
            dre_itr.setdefault((x["DT_INI_EXERC"], x["DT_FIM_EXERC"]), {}).setdefault(x["DT_REFER"], []).append(x)
        for (ini, fim), porref in dre_itr.items():
            rows = porref.get(fim) or next(iter(porref.values()))
            v = lucro_ctrl(rows)
            if v is None:
                continue
            if ini[5:] == "01-01" and fim[5:] == "09-30":
                ytd9[int(fim[:4])] = v
            if {"03-31": "01-01", "06-30": "04-01", "09-30": "07-01"}.get(fim[5:]) == ini[5:]:
                tri[fim] = v
        refs = sorted({x["DT_REFER"] for x in M if x["ARQ"] == "ITR"})
        for r in refs:
            y, m = r[:4], r[5:7]
            divytd[r] = dividendos(per("DFC_MI_con", "ITR", ini=f"{y}-01-01", fim=r, ref=r))
        for y, a in anual.items():
            if y in ytd9 and a["lucro"] is not None and ytd9[y] is not None:
                tri[f"{y}-12-31"] = a["lucro"] - ytd9[y]
        q = [(k, tri[k]) for k in sorted(tri)][-8:]
        ref = max(refs) if refs and max(refs) > f"{anos[-1]}-12-31" else f"{anos[-1]}-12-31"
        y = int(ref[:4])
        lucro12 = sum(v for _, v in q[-4:])
        pl_atual = pl_ctrl(per("BPP_con", "ITR", ref=ref)) if ref[5:] != "12-31" else anual[y]["pl"]
        if ref[5:] != "12-31":
            div12 = anual[y - 1]["div"] - divytd.get(f"{y-1}-{ref[5:]}", 0) + divytd[ref]
        else:
            div12 = anual[y]["div"]
        cap = sorted([x for x in M if x["TABELA"] == "composicao_capital"], key=lambda x: x["DT_REFER"])[-1]
        n = sum(num(cap[k]) for k in ("QT_ACAO_ORDIN_CAP_INTEGR", "QT_ACAO_PREF_CAP_INTEGR")) - sum(num(cap[k]) for k in ("QT_ACAO_ORDIN_TESOURO", "QT_ACAO_PREF_TESOURO"))
        if n < 1e8:  # algumas empresas informam a quantidade em milhares
            n *= 1000
        preco, precos, ydivs = yahoo(at["ticker"])
        yd = {}
        for dt, v in ydivs:
            yd[dt.year] = yd.get(dt.year, 0) + v
        ult5 = [a for a in sorted(anual) if a <= y and a >= y - 5][-5:]
        if ref[5:] == "12-31":
            ult5 = [a for a in sorted(anual) if a <= y][-5:]
        if at["ticker"] == "BBDC4":  # a DFC do Bradesco não traz todos os proventos pagos em alguns anos: usa o Yahoo
            from datetime import datetime, timezone, timedelta
            lim = datetime.now(timezone.utc) - timedelta(days=365)
            div12 = sum(v for dt, v in ydivs if dt >= lim) * n / 1000
            for a in anual:
                if a in yd:
                    anual[a]["div"] = yd[a] * n / 1000
        pls, pvps, dys = [], [], []
        for a in ult5:
            p = precos.get(f"{a}-12")
            A = anual[a]
            if not p or A["lucro"] is None:
                continue
            if A["lucro"] > 0:
                pls.append(p / (A["lucro"] * 1000 / n))
            if A["pl"]:
                pvps.append(p / (A["pl"] * 1000 / n))
            dys.append(A["div"] * 1000 / n / p)
        sl = sum(anual[a]["lucro"] for a in ult5)
        payout = min(sum(anual[a]["div"] for a in ult5) / sl, 1.0) if sl > 0 else None
        alertas = []
        if q and q[-1][1] < 0:
            alertas.append("Prejuízo no último trimestre")
        if len(q) == 8:
            a4, b4 = sum(v for _, v in q[4:]), sum(v for _, v in q[:4])
            if b4 > 0 and a4 / b4 - 1 < -0.25:
                alertas.append(f"Lucro dos últimos 4 trimestres {100*(a4/b4-1):.0f}% contra os 4 anteriores")
        out.append({**{k: at[k] for k in ("ticker", "nome", "setor")}, "referencia": ref, "preco_yahoo": preco,
                    "acoes": n, "lucro_12m": lucro12, "lpa_12m": lucro12 * 1000 / n, "vpa": pl_atual * 1000 / n,
                    "roe_12m": lucro12 / pl_atual, "pl_medio_5a": sum(pls) / len(pls) if pls else None,
                    "pvp_medio_5a": sum(pvps) / len(pvps) if pvps else None, "dy_medio_5a": sum(dys) / len(dys) if dys else None,
                    "anos_media": ult5, "div_12m_por_acao": div12 * 1000 / n, "payout_5a": payout,
                    "lucro_trimestral": q, "anual": anual, "yahoo_div_ano": yd, "alertas": alertas})
        print(at["ticker"], ref, "acoes", round(n / 1e6), "lucro12", round(lucro12 / 1e3), "PL", round(pl_atual / 1e3),
              "preco", preco, "div12", round(div12 / 1e3))
    (_AQUI / "saida" / "bancos.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
