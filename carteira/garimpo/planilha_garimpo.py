"""Monta as linhas da aba Garimpo a partir de carteira/saida/garimpo.json.

Saída: carteira/saida/garimpo_planilha.json com
  {"range": "Garimpo!A2:AC<n>", "values": [...], "limpar": "Garimpo!A<n+1>:AD200", "candidatas_novas": [...]}
Escrever "values" com update_formulas e depois limpar o intervalo "limpar".
As colunas de cotação, margem, P/L, P/VP e candidata são fórmulas (mudam com o preço de todo dia).
A coluna Y (notícias) volta a "Não verificado" e a AC (nota) fica vazia: com balanço novo, as notícias
precisam ser conferidas de novo. A coluna AD (lista da última segunda) é da tarefa semanal e não é escrita aqui.
"""
import json
from pathlib import Path

CART = Path(__file__).resolve().parent.parent
FORM = {
    "D": '=IFERROR(GOOGLEFINANCE("BVMF:"&A{r});"")',
    "F": '=IF(OR(D{r}="";E{r}="");"";E{r}/D{r}-1)',
    "H": '=IF(OR(D{r}="";G{r}="");"";IF(G{r}<=0;"";D{r}/G{r}))',
    "J": '=IF(OR(H{r}="";I{r}="");"";H{r}/I{r}-1)',
    "L": '=IF(OR(D{r}="";K{r}="");"";IF(K{r}<=0;"";D{r}/K{r}))',
    "N": '=IF(OR(L{r}="";M{r}="");"";L{r}/M{r}-1)',
    "Z": ('=IF(X{r}<>"";"Conferir dados";IF(OR(U{r}="vermelho";V{r}="vermelho";W{r}="vermelho";LEFT(Y{r};8)="Problema");"Não";'
          'IF(AND(F{r}<>"";F{r}>=0,2;OR(AND(J{r}<>"";J{r}<0);AND(N{r}<>"";N{r}<0)));IF(Y{r}="Ok";"Oportunidade";"Candidata");"Não")))'),
    "AA": ('=IF(X{r}<>"";"Conferir dados";IF(OR(U{r}="vermelho";V{r}="vermelho";O{r}="";S{r}="";LEFT(Y{r};8)="Problema");"Não";'
           'IF(OR(O{r}<0,15;S{r}<0);"Não";IF(AND(MIN(IF(J{r}="";1;J{r});IF(N{r}="";1;N{r}))<=-0,15;IF(J{r}="";TRUE;J{r}<0);'
           'IF(N{r}="";TRUE;N{r}<0));IF(Y{r}="Ok";"Oportunidade";"Candidata");"Não"))))'),
}


def num(x, casas=4):
    return "" if x is None else round(x, casas)


def main():
    d = json.loads((CART / "saida" / "garimpo.json").read_text())
    emp = sorted(d["empresas"], key=lambda e: (e["setor"], e["ticker"]))
    linhas = []
    for i, e in enumerate(emp):
        r = i + 2
        f = {k: v.format(r=r) for k, v in FORM.items()}
        linhas.append([
            e["ticker"], e["nome"], e["setor"], f["D"], num(e["preco_teto"], 2), f["F"],
            num(e["lpa_12m"]), f["H"], num(e["pl_medio_5a"], 2), f["J"],
            num(e["vpa"]), f["L"], num(e["pvp_medio_5a"], 2), f["N"],
            num(e["roe_12m"]), num(e["dl_ebitda"], 2), num(e["payout_mediana_5a"]), num(e["dy_medio_5a"]),
            num(e["lucro_vs_media_5a"]), e["anos_prejuizo"],
            e["item1"], e["item2"], e["item3"], "; ".join(e["suspeito"]), "Não verificado",
            f["Z"], f["AA"], "'" + e["referencia"], "",
        ])
    for x in d["erros"]:
        r = len(linhas) + 2
        linhas.append([x["ticker"], x.get("nome", ""), x.get("setor", "")] + [""] * 17 +
                      ["sem dado"] * 3 + ["Não deu para calcular: " + x["erro"][:80], "Não verificado", "Não", "Não", "", ""])
    n = len(linhas) + 1
    out = {"range": f"Garimpo!A2:AC{n}", "values": linhas, "limpar": f"Garimpo!A{n + 1}:AD200"}
    (CART / "saida" / "garimpo_planilha.json").write_text(json.dumps(out, ensure_ascii=False))
    print(len(linhas), "linhas ->", out["range"], "| limpar", out["limpar"])


if __name__ == "__main__":
    main()
