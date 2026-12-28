import csv, json, re, collections
cad = {r['CNPJ_CIA']: r for r in csv.DictReader(open('.cache_garimpo/cad.csv', encoding='latin-1'), delimiter=';') if r['SIT'] == 'ATIVO'}
vm26 = list(csv.DictReader(open('.cache_garimpo/fca_cia_aberta_valor_mobiliario_2026.csv', encoding='latin-1'), delimiter=';'))
vm25 = list(csv.DictReader(open('.cache_garimpo/fca_cia_aberta_valor_mobiliario_2025.csv', encoding='latin-1'), delimiter=';'))
c26 = {v['CNPJ_Companhia'] for v in vm26}
vm = vm26 + [v for v in vm25 if v['CNPJ_Companhia'] not in c26]
SET = {
 'Energia Elétrica':'Energia','Emp. Adm. Part. - Energia Elétrica':'Energia',
 'Saneamento, Serv. Água e Gás':'Saneamento','Emp. Adm. Part. - Saneamento, Serv. Água e Gás':'Saneamento',
 'Bancos':'Bancos','Intermediação Financeira':'Bancos','Emp. Adm. Part. - Intermediação Financeira':'Bancos',
 'Seguradoras e Corretoras':'Seguros','Emp. Adm. Part. - Seguradoras e Corretoras':'Seguros',
 'Bolsas de Valores/Mercadorias e Futuros':'Bolsa (B3)',
 'Alimentos':'Alimentos','Emp. Adm. Part. - Alimentos':'Alimentos',
 'Máquinas, Equipamentos, Veículos e Peças':'Bens industriais','Emp. Adm. Part. - Máqs., Equip., Veíc. e Peças':'Bens industriais',
 'Metalurgia e Siderurgia':'Mineração e siderurgia','Emp. Adm. Part. - Metalurgia e Siderurgia':'Mineração e siderurgia',
 'Extração Mineral':'Mineração e siderurgia','Emp. Adm. Part. - Extração Mineral':'Mineração e siderurgia',
 'Petróleo e Gás':'Petróleo','Emp. Adm. Part. - Petróleo e Gás':'Petróleo',
 'Papel e Celulose':'Papel e celulose','Emp. Adm. Part. - Papel e Celulose':'Papel e celulose',
 'Petroquímicos e Borracha':'Química',
 'Serviços Transporte e Logística':'TRANSPORTE','Emp. Adm. Part. - Serviços Transporte e Logística':'TRANSPORTE',
 'Emp. Adm. Part. - Sem Setor Principal':'HOLDING',
}
rows = {}
for v in vm:
    if v['Mercado'] != 'Bolsa' or v['Valor_Mobiliario'] not in ('Ações Ordinárias', 'Ações Preferenciais', 'Units'): continue
    if v['Data_Fim_Negociacao']: continue
    tk = v['Codigo_Negociacao'].strip().upper()
    if not re.fullmatch(r'[A-Z0-9]{4}\d{1,2}', tk): continue
    c = cad.get(v['CNPJ_Companhia'])
    if not c: continue
    setor = SET.get(c['SETOR_ATIV'])
    if tk == 'VULC3': setor = 'Calçados (só VULC3)'
    if tk == 'VBBR3': setor = 'Petróleo'
    if not setor: continue
    rows[tk] = {'ticker': tk, 'empresa': c['DENOM_COMERC'] or c['DENOM_SOCIAL'], 'cnpj': c['CNPJ_CIA'], 'cd_cvm': c['CD_CVM'],
                'setor_cvm': c['SETOR_ATIV'], 'setor': setor, 'situacao': c['SIT_EMISSOR']}
json.dump(list(rows.values()), open('candidatos_brutos.json', 'w'), ensure_ascii=False, indent=1)
print(len(rows))
print(collections.Counter(r['setor'] for r in rows.values()))
print(collections.Counter(r['situacao'] for r in rows.values()))
for r in rows.values():
    if r['setor'] in ('TRANSPORTE', 'HOLDING', 'Alimentos'): print(r['setor'], r['ticker'], r['empresa'])
