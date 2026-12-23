"""Baixa da CVM os arquivos de balanços (DFP e ITR) e os informes dos FIIs.

Os arquivos do ano corrente e do anterior são baixados de novo a cada execução,
porque a CVM vai acrescentando os balanços e informes novos neles.
"""
import sys
from datetime import date
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parent
sys.path.insert(0, str(REPO))
import atualizar_dados as ad  # noqa: E402

CVM = "https://dados.cvm.gov.br/dados"
CIA = REPO / ".cache_cvm"
FII = REPO / ".cache_fii"
CIA.mkdir(exist_ok=True)
FII.mkdir(exist_ok=True)

ano = date.today().year
for a in range(ano - 6, ano + 1):
    ad.baixar(f"{CVM}/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_{a}.zip", CIA / f"dfp_cia_aberta_{a}.zip", forcar=a >= ano - 1)
for a in range(ano - 2, ano + 1):
    ad.baixar(f"{CVM}/CIA_ABERTA/DOC/ITR/DADOS/itr_cia_aberta_{a}.zip", CIA / f"itr_cia_aberta_{a}.zip", forcar=a >= ano - 1)
for a in range(ano - 5, ano + 1):
    ad.baixar(f"{CVM}/FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_{a}.zip", FII / f"inf_mensal_fii_{a}.zip", forcar=a >= ano - 1)
for a in range(ano - 1, ano + 1):
    ad.baixar(f"{CVM}/FII/DOC/INF_TRIMESTRAL/DADOS/inf_trimestral_fii_{a}.zip", FII / f"inf_trimestral_fii_{a}.zip", forcar=a >= ano - 1)
print("arquivos:", sorted(p.name for p in CIA.glob("*.zip")), sorted(p.name for p in FII.glob("*.zip")))
