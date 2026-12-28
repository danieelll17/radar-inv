# Garimpo

Ideia: passar o mesmo checklist (modos Renda e Crescimento) por todas as ações da B3, não só as da carteira,
e mostrar as 10 melhores de cada modo numa aba "Garimpo" e numa seção "Fora da carteira" da página.
Antes de mostrar, ler notícias e o último balanço de cada candidata.

Setores definidos pelo Daniel em 23/12/2026:

- Entram: energia elétrica, saneamento, bancos e seguradoras, bolsa e serviços financeiros (B3),
  alimentos básicos (sem bebidas), bens industriais, mineração e siderurgia, petróleo, papel e celulose,
  química. Da moda e calçados, só a Vulcabras (VULC3).
- Ficam fora: bebidas, saúde, locação de carros e logística, tecnologia, educação, shoppings (ações),
  agronegócio, frigoríficos, varejo, construção civil, aéreas, telefonia, turismo, moda e calçados
  (menos VULC3), empresas em recuperação judicial ou com pouco negócio na bolsa.
- Em aberto: concessões de rodovias e aeroportos (Motiva, Ecorodovias). Sugestão do Claude: incluir.


## Rotina trimestral (tarefa agendada "Garimpo trimestral", dia 21 de abril, maio, agosto e novembro)

Roda logo depois de cada temporada de balanços (anual até 31/03, trimestrais até 15/05, 14/08 e 14/11).
A cotação, a margem, o P/L, o P/VP e as colunas de candidata são fórmulas e mudam todo dia sozinhas;
só o preço teto, as médias de 5 anos e os itens 1 a 3 dependem de balanço e são refeitos aqui.

```
python carteira/baixar_dados.py               # DFP e ITR da CVM (cache .cache_cvm)
python carteira/garimpo/gerar_garimpo.py      # -> carteira/saida/garimpo.json
python carteira/garimpo/planilha_garimpo.py   # -> carteira/saida/garimpo_planilha.json
```

1. Antes de escrever, leia Garimpo!A1:AD200 e guarde as colunas X, Y e AC de cada ação (para o resumo).
2. Revise as notas datadas de `NOTA_MANUAL` em `gerar_garimpo.py`: se o motivo já saiu dos 12 meses do balanço
   (ex.: emissão de ações de 2026 já totalmente dentro dos números), apague a nota e rode os dois scripts de novo.
3. Escreva `values` em `range` com update_formulas e limpe o intervalo `limpar` (só A:AC; não apague AD acima dele).
4. Para cada ação com "Candidata" em Z ou AA, confira notícias e o release do balanço (fontes datadas) e escreva
   Y = "Ok", "Atenção: ..." ou "Problema: ..." e AC = uma ou duas frases do que foi lido. Problema concreto
   (fraude, recuperação judicial, corte de dividendo anunciado, prejuízo recorrente) vai em "Problema".
   Lucro inflado por efeito pontual ou mudança no número de ações vai em X (dado suspeito), com o motivo.
5. A lista de empresas (`liquidas.json`) é fixa; refazer só se o Daniel pedir (lista.py + liquidez na planilha).

## Pendências (combinadas com o Daniel em 28/12/2026, fazer mais pra frente)

Em 28/12/2026, 29 das 67 empresas estavam travadas em "Conferir dados". Plano em duas partes:

1. Ajustes no cálculo (barato, só código), 11 empresas:
   - "prejuízo no último trimestre" (MYPK3, CMIN3, CSNA3, BRAV3, BRKM5, UNIP6, IRBR3) deixa de ser dado suspeito
     e vira "Não" automático até voltar a dar lucro;
   - usar a quantidade de ações atual quando houve emissão (VULC3, EGIE3) e apagar as notas manuais;
   - ler o balanço da Camil (CAML3, ano fiscal até fevereiro) e do ABC Brasil (ABCB4).
2. Leitura dos balanços (mais pesado, empresa por empresa), 19 empresas:
   - lucro 12m mais que o dobro da média de 5 anos: BMGB4, PINE4, EMBJ3, MOTV3, AXIA3, CBAV3, OPCT3, UGPA3, VBBR3, SAUD3
     → ver se é efeito pontual e refazer o preço teto com o lucro recorrente;
   - payout, preço teto, DY ou P/L fora do normal: AURE3, GOAU4, WIZC3, BRAP4, CSMG3, POMO4, ORVR3 (PETR4 e VALE3 já estão
     na carteira) → tirar dividendo extraordinário ou prejuízo pontual.
PASS3 (sem histórico de preço) fica de fora.
