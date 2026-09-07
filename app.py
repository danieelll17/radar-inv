
import streamlit as st
import pandas as pd
import numpy as np

st.set_page_config(
    page_title="Radar de Investimentos",
    page_icon="📡",
    layout="wide",
)

# -----------------------------
# Utilidades
# -----------------------------
def clamp(value, low=0, high=100):
    return max(low, min(high, value))

def score_higher(value, bad, good):
    """Quanto maior, melhor."""
    if good == bad:
        return 50
    return clamp((value - bad) / (good - bad) * 100)

def score_lower(value, good, bad):
    """Quanto menor, melhor."""
    if bad == good:
        return 50
    return clamp((bad - value) / (bad - good) * 100)

def fmt_num(v, suffix="", decimals=1):
    if pd.isna(v):
        return "—"
    return f"{v:.{decimals}f}{suffix}"

@st.cache_data
def load_data():
    return pd.read_csv("ativos_demo.csv")

def calc_action_score(row):
    # Qualidade
    roic = score_higher(row["roic"], 5, 20)
    roe = score_higher(row["roe"], 5, 22)
    margem = score_higher(row["margem_liq"], 3, 20)
    crescimento = score_higher(row["crescimento_lucro_5a"], -5, 15)
    qualidade = np.mean([roic, roe, margem, crescimento])

    # Valuation
    pl = score_lower(row["pl"], 8, 22)
    pvp = score_lower(row["pvp"], 1.2, 4.0)
    evebitda = score_lower(row["ev_ebitda"], 5, 14)
    desconto = score_higher(row["desconto_ref_pct"], 0, 35)
    valuation = np.mean([pl, pvp, evebitda, desconto])

    # Risco
    divida = score_lower(row["divida_ebitda"], 0.5, 3.5)
    consistencia = score_higher(row["consistencia"], 50, 100)
    risco = np.mean([divida, consistencia])

    # Renda
    dy = score_higher(row["dy"], 2, 10)
    payout = 100 if 25 <= row["payout"] <= 75 else 60 if 10 <= row["payout"] <= 90 else 30
    renda = np.mean([dy, payout])

    final = 0.35*qualidade + 0.30*valuation + 0.20*risco + 0.15*renda
    return qualidade, valuation, risco, renda, final

def calc_fii_score(row):
    # Qualidade
    vacancia = score_lower(row["vacancia"], 3, 18)
    diversificacao = score_higher(row["diversificacao"], 45, 95)
    consistencia = score_higher(row["consistencia"], 50, 100)
    qualidade = np.mean([vacancia, diversificacao, consistencia])

    # Valuation
    pvp = score_lower(row["pvp"], 0.85, 1.15)
    desconto = score_higher(row["desconto_ref_pct"], 0, 20)
    valuation = np.mean([pvp, desconto])

    # Risco
    alavancagem = score_lower(row["alavancagem"], 5, 30)
    risco = np.mean([alavancagem, consistencia])

    # Renda
    dy = score_higher(row["dy"], 6, 13)
    renda = np.mean([dy, consistencia])

    final = 0.30*qualidade + 0.30*valuation + 0.20*risco + 0.20*renda
    return qualidade, valuation, risco, renda, final

def score_dataset(df):
    rows = []
    for _, row in df.iterrows():
        if row["tipo"] == "Ação":
            q, v, r, y, f = calc_action_score(row)
        else:
            q, v, r, y, f = calc_fii_score(row)
        rows.append({
            **row.to_dict(),
            "qualidade": q,
            "valuation": v,
            "risco": r,
            "renda": y,
            "nota": f
        })
    return pd.DataFrame(rows)

df = score_dataset(load_data())

# -----------------------------
# Cabeçalho
# -----------------------------
st.title("📡 Radar de Investimentos")
st.caption("Protótipo V1 • Ações + FIIs • Ranking fundamentalista e de desconto")

st.warning(
    "⚠️ **DADOS SIMULADOS PARA DEMONSTRAÇÃO.** "
    "Este protótipo não usa cotações atuais e não constitui recomendação de investimento."
)

# -----------------------------
# Sidebar / filtros
# -----------------------------
with st.sidebar:
    st.header("🔎 Filtros")
    tipos = st.multiselect(
        "Tipo de ativo",
        ["Ação", "FII"],
        default=["Ação", "FII"]
    )
    nota_min = st.slider("Nota mínima", 0, 100, 60)
    desconto_min = st.slider("Desconto de referência mínimo", -20, 50, 0, format="%d%%")
    dy_min = st.slider("Dividend Yield mínimo", 0.0, 15.0, 0.0, step=0.5, format="%.1f%%")

    st.divider()
    st.subheader("Perfil")
    perfil = st.selectbox(
        "Prioridade visual",
        ["Equilibrado", "Valor", "Dividendos", "Qualidade"]
    )
    st.caption("Na V1 o perfil reorganiza a visualização; na próxima versão ele poderá alterar os pesos da nota.")

filtered = df[
    (df["tipo"].isin(tipos)) &
    (df["nota"] >= nota_min) &
    (df["desconto_ref_pct"] >= desconto_min) &
    (df["dy"] >= dy_min)
].copy()

if perfil == "Valor":
    filtered = filtered.sort_values(["valuation", "nota"], ascending=False)
elif perfil == "Dividendos":
    filtered = filtered.sort_values(["renda", "nota"], ascending=False)
elif perfil == "Qualidade":
    filtered = filtered.sort_values(["qualidade", "nota"], ascending=False)
else:
    filtered = filtered.sort_values("nota", ascending=False)

# -----------------------------
# KPIs
# -----------------------------
c1, c2, c3, c4 = st.columns(4)
c1.metric("Ativos encontrados", len(filtered))
c2.metric("Nota média", f"{filtered['nota'].mean():.0f}/100" if len(filtered) else "—")
c3.metric("Maior nota", f"{filtered['nota'].max():.0f}/100" if len(filtered) else "—")
c4.metric("DY médio", f"{filtered['dy'].mean():.1f}%" if len(filtered) else "—")

tab1, tab2, tab3 = st.tabs(["🏆 Ranking", "🔬 Analisar ativo", "ℹ️ Como funciona"])

# -----------------------------
# Ranking
# -----------------------------
with tab1:
    st.subheader("Ranking de oportunidades")
    if filtered.empty:
        st.info("Nenhum ativo atende aos filtros atuais.")
    else:
        show = filtered[[
            "ticker", "nome", "tipo", "setor", "nota",
            "qualidade", "valuation", "risco", "renda",
            "desconto_ref_pct", "dy"
        ]].copy()

        show = show.rename(columns={
            "ticker": "Ticker",
            "nome": "Nome",
            "tipo": "Tipo",
            "setor": "Setor",
            "nota": "Nota",
            "qualidade": "Qualidade",
            "valuation": "Preço/Valuation",
            "risco": "Risco",
            "renda": "Renda",
            "desconto_ref_pct": "Desconto ref. %",
            "dy": "DY %"
        })

        for col in ["Nota", "Qualidade", "Preço/Valuation", "Risco", "Renda", "Desconto ref. %", "DY %"]:
            show[col] = show[col].round(1)

        st.dataframe(
            show,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Nota": st.column_config.ProgressColumn("Nota", min_value=0, max_value=100, format="%.0f"),
                "Qualidade": st.column_config.ProgressColumn("Qualidade", min_value=0, max_value=100, format="%.0f"),
                "Preço/Valuation": st.column_config.ProgressColumn("Valuation", min_value=0, max_value=100, format="%.0f"),
            }
        )

        st.subheader("Top 10 por nota")
        chart = filtered.head(10).set_index("ticker")[["nota", "qualidade", "valuation"]]
        st.bar_chart(chart)

# -----------------------------
# Detalhe
# -----------------------------
with tab2:
    if df.empty:
        st.info("Sem dados.")
    else:
        ticker = st.selectbox("Escolha o ativo", df.sort_values("ticker")["ticker"].tolist())
        row = df[df["ticker"] == ticker].iloc[0]

        st.subheader(f"{row['ticker']} — {row['nome']}")
        st.caption(f"{row['tipo']} • {row['setor']}")

        a, b, c, d, e = st.columns(5)
        a.metric("Nota geral", f"{row['nota']:.0f}/100")
        b.metric("Qualidade", f"{row['qualidade']:.0f}/100")
        c.metric("Valuation", f"{row['valuation']:.0f}/100")
        d.metric("Risco", f"{row['risco']:.0f}/100")
        e.metric("Renda", f"{row['renda']:.0f}/100")

        st.progress(int(row["nota"]))

        if row["nota"] >= 80:
            st.success("🟢 Forte no radar pelos critérios desta versão.")
        elif row["nota"] >= 65:
            st.info("🟡 Interessante, mas merece análise adicional.")
        else:
            st.error("🔴 Pontuação baixa pelos critérios desta versão.")

        st.markdown("#### Indicadores")
        if row["tipo"] == "Ação":
            dados = pd.DataFrame({
                "Indicador": [
                    "P/L", "P/VP", "EV/EBITDA", "ROIC", "ROE",
                    "Margem líquida", "Dívida líquida/EBITDA",
                    "Crescimento do lucro (5a)", "DY", "Payout",
                    "Desconto de referência"
                ],
                "Valor": [
                    fmt_num(row["pl"], "x"),
                    fmt_num(row["pvp"], "x"),
                    fmt_num(row["ev_ebitda"], "x"),
                    fmt_num(row["roic"], "%"),
                    fmt_num(row["roe"], "%"),
                    fmt_num(row["margem_liq"], "%"),
                    fmt_num(row["divida_ebitda"], "x"),
                    fmt_num(row["crescimento_lucro_5a"], "%"),
                    fmt_num(row["dy"], "%"),
                    fmt_num(row["payout"], "%"),
                    fmt_num(row["desconto_ref_pct"], "%"),
                ]
            })
        else:
            dados = pd.DataFrame({
                "Indicador": [
                    "P/VP", "DY", "Vacância", "Alavancagem",
                    "Diversificação", "Consistência", "Desconto de referência"
                ],
                "Valor": [
                    fmt_num(row["pvp"], "x"),
                    fmt_num(row["dy"], "%"),
                    fmt_num(row["vacancia"], "%"),
                    fmt_num(row["alavancagem"], "%"),
                    fmt_num(row["diversificacao"], "/100"),
                    fmt_num(row["consistencia"], "/100"),
                    fmt_num(row["desconto_ref_pct"], "%"),
                ]
            })

        st.dataframe(dados, use_container_width=True, hide_index=True)

        st.markdown("#### Leitura rápida")
        motivos = []
        alertas = []

        if row["qualidade"] >= 75:
            motivos.append("boa pontuação de qualidade")
        if row["valuation"] >= 75:
            motivos.append("valuation atraente pelos critérios do protótipo")
        if row["renda"] >= 75:
            motivos.append("boa pontuação de renda")
        if row["risco"] < 55:
            alertas.append("risco acima do desejável")
        if row["desconto_ref_pct"] < 0:
            alertas.append("negocia acima da referência usada na demonstração")
        if row["tipo"] == "Ação" and row["divida_ebitda"] > 2.5:
            alertas.append("endividamento elevado")
        if row["tipo"] == "FII" and row["vacancia"] > 12:
            alertas.append("vacância elevada")

        if motivos:
            st.write("**Pontos positivos:** " + "; ".join(motivos) + ".")
        if alertas:
            st.write("**Pontos de atenção:** " + "; ".join(alertas) + ".")
        if not motivos and not alertas:
            st.write("O ativo ficou em uma faixa intermediária nos critérios simulados.")

# -----------------------------
# Explicação
# -----------------------------
with tab3:
    st.subheader("Como a nota é calculada")
    st.markdown(
        """
        O protótipo separa a análise em quatro blocos:

        - **Qualidade:** rentabilidade, margens, crescimento e consistência.
        - **Valuation:** múltiplos e desconto em relação a uma referência.
        - **Risco:** endividamento/alavancagem e estabilidade.
        - **Renda:** dividend yield e sustentabilidade dos pagamentos.

        **Pesos da V1:**
        - Ações: Qualidade 35% • Valuation 30% • Risco 20% • Renda 15%.
        - FIIs: Qualidade 30% • Valuation 30% • Risco 20% • Renda 20%.

        A nota serve como **triagem**, não como recomendação de compra.
        Na próxima etapa, os dados simulados poderão ser substituídos por fontes reais e atualizadas.
        """
    )

st.divider()
st.caption("Radar de Investimentos V1 • Protótipo educacional • Dados simulados")
