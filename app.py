import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import datetime
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="Meu Controle Financeiro", page_icon="💰", layout="wide")


# --- TELA DE SENHA ---
def verificar_senha():
    if st.session_state.get("autenticado"):
        return True

    st.title("🔒 Acesso Restrito")
    st.caption("Digite a senha para abrir o seu painel financeiro.")

    with st.form("form_login"):
        senha_digitada = st.text_input("Senha", type="password")
        entrar = st.form_submit_button("Entrar")

        if entrar:
            senha_correta = st.secrets.get("app_password", "")
            if senha_correta and senha_digitada == senha_correta:
                st.session_state["autenticado"] = True
                st.rerun()
            else:
                st.error("Senha incorreta.")
    return False


if not verificar_senha():
    st.stop()

# Atualização automática a cada 3 minutos (180.000 ms)
st_autorefresh(interval=180 * 1000, key="auto_refresh_3min")

with st.sidebar:
    if st.button("Sair / Bloquear"):
        st.session_state["autenticado"] = False
        st.rerun()

st.title("💰 Controle Financeiro & Patrimônio")
st.caption(
    f"Sincronização automática ativa (3 min) • Última leitura: {datetime.now().strftime('%H:%M:%S')}"
)

if "transacoes" not in st.session_state:
    st.session_state.transacoes = pd.DataFrame([
        {
            "Data": "2026-12-01",
            "Tipo": "Entrada (Pix)",
            "Categoria": "Salário / Renda",
            "Descricao": "Pix Recebido",
            "Valor": 3200.00,
        },
        {
            "Data": "2026-12-02",
            "Tipo": "Saída (Débito/Pix)",
            "Categoria": "Alimentação",
            "Descricao": "Supermercado",
            "Valor": 350.00,
        },
        {
            "Data": "2026-12-03",
            "Tipo": "Saída (Débito/Pix)",
            "Categoria": "Transporte",
            "Descricao": "Combustível",
            "Valor": 95.00,
        },
        {
            "Data": "2026-12-04",
            "Tipo": "Saída (Débito/Pix)",
            "Categoria": "Lazer",
            "Descricao": "iFood / Lanche",
            "Valor": 68.50,
        },
    ])

if "investimentos" not in st.session_state:
    st.session_state.investimentos = pd.DataFrame([
        {"Ativo": "KNCR11", "Classe": "FIIs", "Valor Atual": 1500.00},
        {"Ativo": "VALE3", "Classe": "Ações", "Valor Atual": 1200.00},
        {"Ativo": "Caixinha / CDB", "Classe": "Renda Fixa", "Valor Atual": 2800.00},
    ])

with st.sidebar:
    st.header("➕ Novo Lançamento")
    with st.form("form_lancamento", clear_on_submit=True):
        tipo = st.selectbox(
            "Movimentação",
            ["Entrada (Pix)", "Saída (Débito/Pix)", "Saída (Cartão)"],
        )
        categoria = st.selectbox(
            "Categoria",
            [
                "Salário / Renda",
                "Alimentação",
                "Transporte",
                "Contas Fixas",
                "Lazer",
                "Compras",
                "Outros",
            ],
        )
        descricao = st.text_input("Descrição (ex: Pix cliente, Almoço)")
        valor = st.number_input("Valor (R$)", min_value=0.01, step=10.0, format="%.2f")
        submitted = st.form_submit_button("Registrar Agora", use_container_width=True)

        if submitted and valor > 0:
            nova_linha = pd.DataFrame([{
                "Data": datetime.now().strftime("%Y-%m-%d"),
                "Tipo": tipo,
                "Categoria": categoria,
                "Descricao": descricao if descricao else tipo,
                "Valor": valor,
            }])
            st.session_state.transacoes = pd.concat(
                [nova_linha, st.session_state.transacoes], ignore_index=True
            )
            st.success("Contabilizado!")

df = st.session_state.transacoes
df_inv = st.session_state.investimentos

entradas = df[df["Tipo"].str.contains("Entrada")]["Valor"].sum()
saidas = df[df["Tipo"].str.contains("Saída")]["Valor"].sum()
saldo_conta = entradas - saidas
total_investido = df_inv["Valor Atual"].sum()
patrimonio_total = saldo_conta + total_investido

col1, col2, col3, col4 = st.columns(4)
col1.metric("Saldo em Conta", f"R$ {saldo_conta:,.2f}")
col2.metric("Entradas (Pix)", f"R$ {entradas:,.2f}")
col3.metric("Gastos Totais", f"R$ {saidas:,.2f}")
col4.metric(
    "Patrimônio Total",
    f"R$ {patrimonio_total:,.2f}",
    delta=f"Investido: R$ {total_investido:,.2f}",
)

st.divider()

aba_fluxo, aba_invest = st.tabs(
    ["📊 Fluxo de Caixa & Gastos", "📈 Carteira de Investimentos"]
)

with aba_fluxo:
    c1, c2 = st.columns([1, 1.3])
    with c1:
        st.subheader("Gastos por Categoria")
        df_gastos = df[df["Tipo"].str.contains("Saída")]
        if not df_gastos.empty:
            fig = px.pie(df_gastos, values="Valor", names="Categoria", hole=0.45)
            fig.update_layout(margin=dict(t=20, b=20, l=0, r=0))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Nenhum gasto registrado ainda.")

    with c2:
        st.subheader("Extrato Recente")
        st.dataframe(df, use_container_width=True, hide_index=True)

with aba_invest:
    c3, c4 = st.columns([1, 1.3])
    with c3:
        st.subheader("Distribuição da Carteira")
        fig_inv = px.pie(df_inv, values="Valor Atual", names="Classe", hole=0.45)
        fig_inv.update_layout(margin=dict(t=20, b=20, l=0, r=0))
        st.plotly_chart(fig_inv, use_container_width=True)

    with c4:
        st.subheader("Meus Ativos")
        st.dataframe(df_inv, use_container_width=True, hide_index=True)
