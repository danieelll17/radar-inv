"""Indicadores dos FIIs a partir dos informes mensais/trimestrais da CVM e cotações do Yahoo."""
from pathlib import Path as _P
_AQUI = _P(__file__).resolve().parent
_REPO = _AQUI.parent
(_AQUI / "saida").mkdir(exist_ok=True)

import csv, io, json, sys, zipfile
from pathlib import Path
from datetime import datetime, timezone, timedelta
sys.path.insert(0, str(_AQUI))
from gerar import yahoo  # noqa

D = _REPO / ".cache_fii"
FIIS = {"HGLG11": ("11.728.688/0001-47", "Logística"), "BTLG11": ("11.839.593/0001-09", "Logística"),
        "GGRC11": ("26.614.291/0001-00", "Logística/Industrial"), "VISC11": ("17.554.274/0001-25", "Shoppings"),
        "RZTR11": ("36.501.128/0001-86", "Terras agrícolas"), "XPML11": (None, "Shoppings"),
        "GARE11": ("37.295.919/0001-60", "Logística/Varejo"), "RECR11": ("28.152.272/0001-26", "Papel (CRI)"),
        "KNCR11": ("16.706.958/0001-32", "Papel (CRI)"), "MXRF11": ("97.521.225/0001-25", "Papel (CRI) + híbrido"),
        "KNRI11": ("12.005.956/0001-65", "Lajes e logística")}
XPML = ["07.583.627/0001-61", "28.757.546/0001-00"]
TIJOLO = {"HGLG11", "BTLG11", "GGRC11", "VISC11", "XPML11", "GARE11", "KNRI11"}


def ler(zp, nome):
    with zipfile.ZipFile(zp) as z:
        n = next(x for x in z.namelist() if nome in x)
        for r in csv.DictReader(io.TextIOWrapper(z.open(n), encoding="latin1"), delimiter=";"):
            r["CNPJ"] = r.get("CNPJ_Fundo_Classe") or r.get("CNPJ_Fundo")
            yield r


def f(x):
    try:
        return float((x or "0").replace(",", "."))
    except ValueError:
        return 0.0


comp = {}
for zp in sorted(D.glob("inf_mensal_fii_*.zip")):
    for r in ler(zp, "complemento"):
        k = (r["CNPJ"], r["Data_Referencia"][:7])
        if k not in comp or int(r["Versao"] or 0) >= int(comp[k]["Versao"] or 0):
            comp[k] = r
# XPML: usa o CNPJ com dado mais recente
ult = {c: max((m for (cc, m) in comp if cc == c), default="") for c in XPML}
xp = "28.757.546/0001-00"  # XP Malls (o outro CNPJ com o mesmo ISIN é outro fundo)
print("XPML cnpj", xp, ult)

tri_zip = sorted(D.glob("inf_trimestral_fii_*.zip"))[-1]
imoveis = list(ler(tri_zip, "fii_imovel_" + tri_zip.stem[-4:]))
out = []
for t, (cnpj, seg) in FIIS.items():
    cnpj = cnpj or xp
    meses = sorted(m for (c, m) in comp if c == cnpj)
    vp = {m: f(comp[(cnpj, m)]["Valor_Patrimonial_Cotas"]) for m in meses}
    # desdobramento: o VP cai de uma vez (ex.: 1 para 10) -> ajusta os meses anteriores
    for i in range(len(meses) - 1, 0, -1):
        a, b = vp[meses[i - 1]], vp[meses[i]]
        if b > 0 and a / b > 3:
            fator = round(a / b)
            print("  desdobramento", t, meses[i], fator)
            for m in meses[:i]:
                vp[m] /= fator
    preco, precos, divs = yahoo(t)
    m_atual = meses[-1]
    # P/VP mensal nos últimos 5 anos (fechamento do mês / VP do mesmo mês)
    pvps = [precos[m] / vp[m] for m in meses if m in precos and vp[m] > 0 and m >= f"{int(m_atual[:4])-5}{m_atual[4:]}"]
    lim = datetime.now(timezone.utc) - timedelta(days=365)
    div12 = sum(v for d, v in divs if d >= lim)
    ndiv = sum(1 for d, v in divs if d >= lim)
    # DY médio 5 anos: proventos de cada ano / preço médio do ano
    dys = []
    for y in range(int(m_atual[:4]) - 5, int(m_atual[:4])):
        dv = sum(v for d, v in divs if d.year == y)
        ps = [p for m, p in precos.items() if m.startswith(str(y))]
        if dv and ps:
            dys.append(dv / (sum(ps) / len(ps)))
    # vacância e inadimplência (informe trimestral mais recente)
    im = [r for r in imoveis if r["CNPJ"] == cnpj]
    vac = inad = None
    ref_tri = None
    if im:
        ref_tri = max(r["Data_Referencia"] for r in im)
        vmax = max(int(r["Versao"] or 0) for r in im if r["Data_Referencia"] == ref_tri)
        im = [r for r in im if r["Data_Referencia"] == ref_tri and int(r["Versao"] or 0) == vmax]
        a = sum(f(r["Area"]) for r in im)
        if a > 0:
            vac = sum(f(r["Area"]) * f(r["Percentual_Vacancia"]) for r in im) / a
        rec = sum(f(r["Percentual_Receitas_FII"]) for r in im)
        if rec > 0:
            inad = sum(f(r["Percentual_Receitas_FII"]) * f(r["Percentual_Inadimplencia"]) for r in im) / rec
    out.append({"ticker": t, "segmento": seg, "cnpj": cnpj, "nome": comp[(cnpj, m_atual)].get("CNPJ"), "mes_vp": m_atual,
                "vp": vp[m_atual], "preco": preco, "pvp_medio_5a": sum(pvps) / len(pvps) if pvps else None, "n_meses_pvp": len(pvps),
                "div_12m": div12, "n_div_12m": ndiv, "dy_medio_5a": sum(dys) / len(dys) if dys else None, "anos_dy": len(dys),
                "vacancia": vac, "inad_imoveis": inad, "ref_tri": ref_tri, "n_imoveis": len(im),
                "vp_ha_12m": vp.get(f"{int(m_atual[:4])-1}{m_atual[4:]}")})
    o = out[-1]
    print(t, m_atual, "VP", round(o["vp"], 2), "preço", preco, "P/VP", round(preco / o["vp"], 2), "P/VPmed", o["pvp_medio_5a"] and round(o["pvp_medio_5a"], 2), o["n_meses_pvp"],
          "div12", round(div12, 2), ndiv, "DY12", round(div12 / preco, 3), "DYmed", o["dy_medio_5a"] and round(o["dy_medio_5a"], 3), o["anos_dy"],
          "vac", vac, "inad", inad, ref_tri, len(im), "VP12m", o["vp_ha_12m"])
(_AQUI / "saida" / "fiis.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
