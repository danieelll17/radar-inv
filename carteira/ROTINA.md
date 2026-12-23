# Rotina de atualização da carteira

Atualiza a planilha **Carteira e indicadores** e a página **Radar da minha carteira** com os balanços da CVM
e os informes dos FIIs. Roda uma vez por mês, no dia 20. Os FIIs são atualizados em toda execução (informe
mensal); as empresas e os bancos só quando a CVM tiver um balanço trimestral mais novo que o que está na planilha.

- Planilha (Google Sheets): `1QbWMXeluxOIf0K1P5bPU3tS3oSD1k5c7sUbkmx_bKtI`
- Página (artefato do tipo Data): slug `5ffa0c85-630e-44e5-adda-29e360fafa25`
- Código: pasta `carteira/` deste repositório (`danieelll17/radar-inv`)

## 1. Números

```
python carteira/baixar_dados.py     # baixa DFP, ITR e informes de FII da CVM
python carteira/gerar.py            # empresas  -> carteira/saida/empresas.json
python carteira/gerar_bancos.py     # bancos    -> carteira/saida/bancos.json
python carteira/gerar_fiis.py       # FIIs      -> carteira/saida/fiis.json
python carteira/planilha.py         # monta carteira/saida/planilha.json
```

Os domínios `dados.cvm.gov.br` e `query1.finance.yahoo.com` precisam estar liberados nas configurações do Claude.

## 2. Conferir antes de escrever

- Leia a coluna A das abas Empresas (linhas 8–18), Bancos (8–12), FIIs (7–17) e Lucro trimestral (5–20) e confira se a
  ordem bate com as listas `EMPRESAS`, `BANCOS` e `FIIS` de `planilha.py`. Se o dono comprou um ativo novo, inclua a
  linha na aba certa (copiando o formato e as fórmulas da linha de cima) e no código antes de seguir.
- Leia `Carteira!F5` (balanço usado). Se o balanço mais recente que `planilha.py` imprimiu for o mesmo, **escreva só
  os intervalos da aba FIIs e de `Carteira!F4`** e pule para o passo 4.

## 3. Escrever na planilha

Escreva cada item de `carteira/saida/planilha.json` com `update_formulas` (`range` e `values` como estão).
A planilha está em português: números vão como números JSON; fórmulas novas usam `;` e vírgula decimal.

## 4. Revisão manual (não pular)

Com o balanço novo, leia os resultados divulgados (release ou notícias de cada empresa) e atualize:

- **Empresas!U (Alertas)** e **Bancos!V (Alertas)**: o que muda a leitura do número (efeito pontual, corte de
  dividendos, calote, recuperação judicial, prejuízo). Escreva "Nenhum" quando não houver nada.
- **Empresas!X (Efeito não recorrente no lucro 12m)**: "Sim" só quando um trimestre pontual distorce o lucro de 12
  meses. A Vale está marcada por causa do prejuízo de R$ 21 bi no 4T25: tire o "Sim" quando o 4T25 sair dos 12 meses
  (balanço do 4T26).
- **Bancos!T e U**: Basileia e inadimplência acima de 90 dias do release de cada banco (BB, Itaú, Bradesco).
- **Bancos!A16:G18**: saúde do Nubank e do Inter (Basileia, inadimplência, lucro do trimestre e do mesmo trimestre do
  ano anterior, situação e observação).
- **FIIs!K e L**: vacância física e fonte (relatório gerencial mais recente de cada fundo de tijolo).
  **FIIs!O**: observação (corte de rendimento, calote, reestruturação, vendas de imóveis).
- Política de dividendos: o BB paga 25% do lucro (`PAYOUT_MANUAL` em `planilha.py`); revise se mudar.

Nunca invente número: se não achar a fonte, deixe o valor anterior e diga isso no resumo.

## 5. Relatórios da página

Os textos ficam na aba **Relatórios** da planilha (A = ticker, B = data com apóstrofo na frente, ex. `'20/02/2027`,
C = texto). A página lê essa aba direto. Reescreva o texto de cada ativo que teve novidade (3 a 6 frases, honesto,
dizendo o que mudou no balanço ou no relatório do fundo) e atualize a data. Ativo novo ganha uma linha nova.

## 6. Conferir e avisar

- Se as ferramentas de artefato estiverem disponíveis, leia `data/users/<id>/check` e `runs` do artefato (o id vem de
  `db_whoami`) e corrija o que falhar. Se não estiverem, diga no resumo que a página não foi conferida.
- Mande ao dono um resumo curto em português: o que foi atualizado, vereditos que mudaram (modo Renda e Crescimento),
  alertas novos e o que não deu para atualizar.
