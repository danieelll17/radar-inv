"""
Atualiza os dados fundamentalistas a partir dos balanços oficiais da CVM.

Para cada ativo de ativos.json, baixa os arquivos públicos da CVM (DFP anual e ITR
trimestral), separa as contas da empresa e grava dados/<TICKER>.json com:
- série anual (receita, EBIT, lucro, dividendos pagos, investimentos etc.);
- números dos últimos 12 meses (somando trimestres);
- balanço mais recente (caixa, dívida, patrimônio);
- cotação e histórico de preços (Yahoo Finance), como reserva para o app.

Uso: python atualizar_dados.py
Fonte: https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/
"""
import csv
import io
import json
import sys
import urllib.request
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).parent
PASTA_CACHE = RAIZ / ".cache_cvm"
PASTA_DADOS = RAIZ / "dados"
BASE_CVM = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC"
ANOS_HISTORICO = 6  # anos fechados de DFP
TABELAS = ("DRE_con", "BPA_con", "BPP_con", "DFC_MI_con", "composicao_capital")
UA = {"User-Agent": "Mozilla/5.0 (radar-inv)"}


def baixar(url: str, destino: Path, forcar: bool = False) -> Path | None:
    if destino.exists() and not forcar:
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r:
            destino.write_bytes(r.read())
        return destino
    except Exception as e:  # arquivo ainda não publicado, por exemplo
        print(f"  aviso: não baixou {url}: {e}")
        return None


def linhas_da_empresa(zip_path: Path, cnpjs: set[str]) -> list[dict]:
    saida = []
    with zipfile.ZipFile(zip_path) as zf:
        for nome in zf.namelist():
            if not any(t in nome for t in TABELAS):
                continue
            tabela = next(t for t in TABELAS if t in nome)
            with zf.open(nome) as f:
                for linha in csv.DictReader(io.TextIOWrapper(f, encoding="latin1"), delimiter=";"):
                    if linha.get("CNPJ_CIA") in cnpjs:
                        linha["TABELA"] = tabela
                        linha["ARQ"] = "DFP" if zip_path.name.startswith("dfp") else "ITR"
                        saida.append(linha)
    return saida


def num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


class Contas:
    """Acesso às contas de uma empresa, filtrando por tabela, período e ordem."""

    def __init__(self, linhas: list[dict]):
        self.l = linhas

    def filtro(self, tabela, arq=None, fim=None, inicio=None, ordem="ÚLTIMO", refer=None):
        out = []
        for x in self.l:
            if x["TABELA"] != tabela or x.get("ORDEM_EXERC") != ordem:
                continue
            if arq and x["ARQ"] != arq:
                continue
            if fim and x.get("DT_FIM_EXERC") != fim:
                continue
            if inicio and x.get("DT_INI_EXERC") != inicio:
                continue
            if refer and x.get("DT_REFER") != refer:
                continue
            out.append(x)
        return out

    @staticmethod
    def conta(linhas, codigo):
        return sum(num(x["VL_CONTA"]) for x in linhas if x["CD_CONTA"] == codigo)

    @staticmethod
    def por_nome(linhas, prefixo, palavras, sinal=None, excluir=()):
        total = 0.0
        for x in linhas:
            cd, ds = x["CD_CONTA"], x["DS_CONTA"].lower()
            if not cd.startswith(prefixo) or cd.count(".") != prefixo.count(".") + 1:
                continue
            if any(p in ds for p in palavras) and not any(e in ds for e in excluir):
                v = num(x["VL_CONTA"])
                if sinal == "neg" and v > 0:
                    continue
                total += v
        return total


def resultado(linhas_dre, linhas_dfc, classe):
    """Extrai os números de um período (DRE + DFC), em R$ mil."""
    c = Contas
    lpa_classe = None
    for x in linhas_dre:
        if x["CD_CONTA"].startswith("3.99.01.") and x["DS_CONTA"].strip().upper() == classe:
            lpa_classe = num(x["VL_CONTA"])
    return {
        "receita": c.conta(linhas_dre, "3.01"),
        "ebit": c.conta(linhas_dre, "3.05"),
        "resultado_financeiro": c.conta(linhas_dre, "3.06"),
        "lucro_antes_ir": c.conta(linhas_dre, "3.07"),
        "ir": c.conta(linhas_dre, "3.08"),
        "outras_receitas_oper": c.conta(linhas_dre, "3.04.04"),
        "lucro": c.conta(linhas_dre, "3.11.01") or c.conta(linhas_dre, "3.11"),
        "lpa_classe": lpa_classe,
        "depreciacao": c.por_nome(linhas_dfc, "6.01.01", ("deprecia",)),
        "caixa_operacional": c.conta(linhas_dfc, "6.01"),
        "capex": -c.por_nome(linhas_dfc, "6.02", ("imobilizado", "intangível", "intangivel"), sinal="neg", excluir=("venda",)),
        "dividendos_pagos": -c.por_nome(linhas_dfc, "6.03", ("dividendo", "juros sobre capital", "juros sobre o capital"), sinal="neg"),
        "recompra": -c.por_nome(linhas_dfc, "6.03", ("recompra", "tesouraria"), sinal="neg"),
    }


def balanco(linhas_bpa, linhas_bpp):
    c = Contas
    pl_total = c.conta(linhas_bpp, "2.03")
    minoritarios = c.por_nome(linhas_bpp, "2.03", ("não controladores", "nao controladores"))
    return {
        "ativo_total": c.conta(linhas_bpa, "1"),
        "caixa": c.conta(linhas_bpa, "1.01.01") + c.conta(linhas_bpa, "1.01.02"),
        "divida_bruta": c.conta(linhas_bpp, "2.01.04") + c.conta(linhas_bpp, "2.02.01"),
        "patrimonio": pl_total - minoritarios,
    }


def cotacao_yahoo(ticker: str):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}.SA?range=10y&interval=1mo"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            j = json.load(r)["chart"]["result"][0]
        meta = j["meta"]
        hist = [
            {"data": datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%d"), "fechamento": round(c, 2)}
            for t, c in zip(j["timestamp"], j["indicators"]["quote"][0]["close"])
            if c is not None
        ]
        return {
            "preco": meta.get("regularMarketPrice"),
            "data_preco": datetime.fromtimestamp(meta.get("regularMarketTime", 0), tz=timezone.utc).strftime("%Y-%m-%d"),
            "historico_mensal": hist,
        }
    except Exception as e:
        print(f"  aviso: cotação {ticker} indisponível: {e}")
        return {"preco": None, "data_preco": None, "historico_mensal": []}


def montar(ativo: dict, linhas: list[dict]) -> dict:
    ct = Contas(linhas)
    classe = ativo.get("classe", "ON").upper()

    # Anos fechados (DFP)
    anos_dfp = sorted({x["DT_FIM_EXERC"][:4] for x in linhas if x["ARQ"] == "DFP" and x["TABELA"] == "DRE_con" and x["ORDEM_EXERC"] == "ÚLTIMO"})
    anual = []
    for a in anos_dfp:
        fim = f"{a}-12-31"
        dre = ct.filtro("DRE_con", "DFP", fim=fim)
        dfc = ct.filtro("DFC_MI_con", "DFP", fim=fim)
        bpa = ct.filtro("BPA_con", "DFP", fim=fim) or ct.filtro("BPA_con", "DFP", refer=fim)
        bpp = ct.filtro("BPP_con", "DFP", fim=fim) or ct.filtro("BPP_con", "DFP", refer=fim)
        if not dre:
            continue
        r = resultado(dre, dfc, classe)
        r.update(balanco(bpa, bpp))
        r["ano"] = int(a)
        anual.append(r)

    # Último trimestre publicado (ITR)
    refs_itr = sorted({x["DT_REFER"] for x in linhas if x["ARQ"] == "ITR" and x["TABELA"] == "DRE_con"})
    ultimo_ano = anual[-1]["ano"] if anual else None
    ttm, ref_ttm, bal = None, None, None
    if refs_itr and ultimo_ano and refs_itr[-1][:4] > str(ultimo_ano):
        ref = refs_itr[-1]
        ano = ref[:4]
        ytd = resultado(
            ct.filtro("DRE_con", "ITR", fim=ref, inicio=f"{ano}-01-01", refer=ref),
            ct.filtro("DFC_MI_con", "ITR", fim=ref, inicio=f"{ano}-01-01", refer=ref),
            classe,
        )
        ano_ant = str(int(ano) - 1)
        fim_ant = f"{ano_ant}{ref[4:]}"
        ytd_ant = resultado(
            ct.filtro("DRE_con", "ITR", fim=fim_ant, inicio=f"{ano_ant}-01-01", ordem="PENÚLTIMO", refer=ref),
            ct.filtro("DFC_MI_con", "ITR", fim=fim_ant, inicio=f"{ano_ant}-01-01", ordem="PENÚLTIMO", refer=ref),
            classe,
        )
        base = anual[-1]
        ttm = {k: base[k] + ytd[k] - ytd_ant[k] for k in ytd if k != "lpa_classe" and isinstance(base.get(k), (int, float))}
        ttm["lucro_ano_ate_agora"] = ytd["lucro"]
        ttm["lucro_ano_ate_agora_ano_anterior"] = ytd_ant["lucro"]
        # lucro só do último trimestre (linha de 3 meses)
        ini_tri = {"03": "01", "06": "04", "09": "07"}.get(ref[5:7])
        if ini_tri:
            ttm["lucro_ultimo_trimestre"] = Contas.conta(
                ct.filtro("DRE_con", "ITR", fim=ref, inicio=f"{ano}-{ini_tri}-01", refer=ref), "3.11.01"
            )
        bal = balanco(ct.filtro("BPA_con", "ITR", refer=ref), ct.filtro("BPP_con", "ITR", refer=ref))
        ref_ttm = ref
    else:
        base = anual[-1]
        ttm = {k: v for k, v in base.items() if k not in ("ano", "lpa_classe")}
        bal = balanco(
            ct.filtro("BPA_con", "DFP", refer=f"{ultimo_ano}-12-31"),
            ct.filtro("BPP_con", "DFP", refer=f"{ultimo_ano}-12-31"),
        )
        ref_ttm = f"{ultimo_ano}-12-31"

    # Ações: equivalente da classe pelo LPA oficial do último ano (lucro ÷ LPA da classe)
    ult = anual[-1]
    acoes_equiv = ult["lucro"] * 1000 / ult["lpa_classe"] if ult.get("lpa_classe") else None
    cap = [x for x in linhas if x["TABELA"] == "composicao_capital"]
    cap = sorted(cap, key=lambda x: x["DT_REFER"])
    acoes = None
    if cap:
        c = cap[-1]
        acoes = {
            "on": num(c["QT_ACAO_ORDIN_CAP_INTEGR"]) - num(c["QT_ACAO_ORDIN_TESOURO"]),
            "pn": num(c["QT_ACAO_PREF_CAP_INTEGR"]) - num(c["QT_ACAO_PREF_TESOURO"]),
            "data": c["DT_REFER"],
        }
        if not acoes_equiv:
            acoes_equiv = acoes["on"] + acoes["pn"]

    return {
        "ticker": ativo["ticker"],
        "nome": ativo["nome"],
        "setor": ativo.get("setor", ""),
        "classe": classe,
        "cnpj": ativo["cnpj"],
        "valores_em": "R$ mil",
        "anual": anual,
        "ultimos_12m": ttm,
        "referencia_12m": ref_ttm,
        "balanco_atual": bal,
        "acoes": acoes,
        "acoes_equivalentes_classe": acoes_equiv,
        "mercado": cotacao_yahoo(ativo["ticker"]),
        "fonte": "CVM, Dados Abertos (DFP e ITR consolidados); cotação: Yahoo Finance",
        "atualizado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
    }


def main():
    ativos = json.loads((RAIZ / "ativos.json").read_text(encoding="utf-8"))
    cnpjs = {a["cnpj"] for a in ativos}
    hoje = date.today()
    zips = []
    for a in range(hoje.year - ANOS_HISTORICO, hoje.year + 1):
        z = baixar(f"{BASE_CVM}/DFP/DADOS/dfp_cia_aberta_{a}.zip", PASTA_CACHE / f"dfp_cia_aberta_{a}.zip", forcar=False)
        if z:
            zips.append(z)
    for a in (hoje.year - 1, hoje.year):
        z = baixar(f"{BASE_CVM}/ITR/DADOS/itr_cia_aberta_{a}.zip", PASTA_CACHE / f"itr_cia_aberta_{a}.zip")
        if z:
            zips.append(z)

    linhas = []
    for z in zips:
        print("lendo", z.name)
        linhas += linhas_da_empresa(z, cnpjs)

    PASTA_DADOS.mkdir(exist_ok=True)
    for ativo in ativos:
        mine = [x for x in linhas if x["CNPJ_CIA"] == ativo["cnpj"]]
        dados = montar(ativo, mine)
        (PASTA_DADOS / f"{ativo['ticker']}.json").write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
        print("gravado", ativo["ticker"])


if __name__ == "__main__":
    sys.exit(main())
