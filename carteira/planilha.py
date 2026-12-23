"""Monta os valores das colunas de números da planilha "Carteira e indicadores".

Lê saida/empresas.json, saida/bancos.json e saida/fiis.json e grava saida/planilha.json:
uma lista de {"range", "values"} para escrever na planilha com a ferramenta update_formulas
do Google Sheets. Só as colunas de números calculados são escritas: fórmulas, alertas,
"Efeito não recorrente", Basileia, inadimplência e vacância ficam para a revisão manual (ROTINA.md).
"""
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
S = AQUI / "saida"

# ordem das linhas na planilha (confira a coluna A antes de escrever)
EMPRESAS = ["VALE3", "TAEE4", "SAPR4", "CPFE3", "UNIP3", "WEGE3", "KLBN4", "KLBN3", "PETR4", "SBSP3", "CMIG4"]  # Empresas!8:18
BANCOS = ["BBAS3", "ITUB4", "BBDC4", "BBSE3", "ITSA4"]  # Bancos!8:12
FIIS = ["HGLG11", "BTLG11", "GGRC11", "GARE11", "KNRI11", "VISC11", "XPML11", "RZTR11", "KNCR11", "MXRF11", "RECR11"]  # FIIs!7:17
# Lucro trimestral!5:20 = EMPRESAS e depois BANCOS

# payout fixado por política anunciada pela empresa (vale até ela mudar a política)
PAYOUT_MANUAL = {"BBAS3": 0.25}


def r4(v):
    return None if v is None else round(v, 4)


def rotulo(data):  # "2026-09-30" -> "3T26"
    return f"{(int(data[5:7]) - 1) // 3 + 1}T{data[2:4]}"


def payout_dy(e, ticker):
    """Payout e DY médio de 5 anos; se a empresa paga hoje menos da metade da média (dividendos
    extraordinários no passado), usa os dos últimos 12 meses."""
    payout, dym = e["payout_5a"], e["dy_medio_5a"]
    nota = ""
    if ticker in PAYOUT_MANUAL:
        return PAYOUT_MANUAL[ticker], dym, "payout da política atual"
    lpa, d12 = e["lpa_12m"], e["div_12m_por_acao"]
    if payout and lpa and lpa > 0 and d12 / lpa < 0.5 * payout:
        payout, dym, nota = d12 / lpa, d12 / e["preco_yahoo"], "média trocada pelos últimos 12 meses"
    return payout, dym, nota


def anos(lucros):  # lucros = [(ano, valor)] ; últimos 5 anos fechados
    u = sorted(lucros)[-5:]
    vals = [v for _, v in u if v is not None]
    return sum(1 for v in vals if v <= 0), (sum(vals) / len(vals)) if vals else None


def main():
    E = {e["ticker"]: e for e in json.loads((S / "empresas.json").read_text())}
    B = {e["ticker"]: e for e in json.loads((S / "bancos.json").read_text())}
    F = {e["ticker"]: e for e in json.loads((S / "fiis.json").read_text())}
    out, notas = [], []

    def col(aba, letra, linha0, vals):
        out.append({"range": f"{aba}!{letra}{linha0}:{letra}{linha0 + len(vals) - 1}", "values": [[v] for v in vals]})

    # Empresas
    linhas = []
    for t in EMPRESAS:
        e = E[t]
        py, dym, nota = payout_dy(e, t)
        if nota:
            notas.append(f"{t}: {nota}")
        prej, media = anos([(int(a), v) for a, v in e["lucro_anual"]])
        linhas.append(dict(E=e["lpa_12m"], G=e["pl_medio_5a"], I=e["vpa"], K=e["pvp_medio_5a"], M=e["roe_12m"], N=e["dl_ebitda"],
                           O=e["div_12m_por_acao"], Q=dym, R=py, V=prej, W=(e["lucro_12m"] / media - 1) if media else None))
    for c in "EGIKMNOQRVW":
        col("Empresas", c, 8, [r4(x[c]) for x in linhas])

    # Bancos
    linhas = []
    for t in BANCOS:
        e = B[t]
        py, dym, nota = payout_dy({**e, "preco_yahoo": e["preco_yahoo"]}, t)
        if nota:
            notas.append(f"{t}: {nota}")
        prej, media = anos([(int(a), v["lucro"]) for a, v in e["anual"].items()])
        linhas.append(dict(E=e["lpa_12m"], G=e["pl_medio_5a"], I=e["vpa"], K=e["pvp_medio_5a"], M=e["roe_12m"], N=e["div_12m_por_acao"],
                           P=dym, Q=py, W=prej, X=(e["lucro_12m"] / media - 1) if media else None))
    for c in "EGIKMNPQWX":
        col("Bancos", c, 8, [r4(x[c]) for x in linhas])

    # FIIs
    linhas = [F[t] for t in FIIS]
    col("FIIs", "D", 7, [r4(x["vp"]) for x in linhas])
    col("FIIs", "F", 7, [r4(x["pvp_medio_5a"]) for x in linhas])
    col("FIIs", "H", 7, [r4(x["div_12m"]) for x in linhas])
    col("FIIs", "J", 7, [r4(x["dy_medio_5a"]) for x in linhas])
    col("FIIs", "M", 7, [r4(x["vp_ha_12m"]) for x in linhas])

    # Lucro trimestral (R$ milhões): cabeçalho com os 8 últimos trimestres
    todos = [E[t] for t in EMPRESAS] + [B[t] for t in BANCOS]
    datas = sorted({d for e in todos for d, _ in e["lucro_trimestral"]})[-8:]
    out.append({"range": "'Lucro trimestral'!B4:I4", "values": [[rotulo(d) for d in datas]]})
    vals = []
    for e in todos:
        q = dict((d, v) for d, v in e["lucro_trimestral"])
        vals.append([round(q[d] / 1000, 1) if d in q else "" for d in datas])
    out.append({"range": "'Lucro trimestral'!B5:I20", "values": vals})

    # data da atualização e balanço usado
    agora = datetime.now(timezone(timedelta(hours=-3))).strftime("%d/%m/%Y %H:%M")
    ref = max(e["referencia"] for e in todos)
    tri = {"03": "1º", "06": "2º", "09": "3º", "12": "4º"}[ref[5:7]]
    out.append({"range": "Carteira!F4:F5", "values": [[agora], [f"{tri} trimestre de {ref[:4]}"]]})

    (S / "planilha.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"{len(out)} intervalos em saida/planilha.json; balanço mais recente: {ref}")
    for n in notas:
        print("nota:", n)


if __name__ == "__main__":
    main()
