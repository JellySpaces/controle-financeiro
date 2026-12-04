import streamlit as st
import pandas as pd
import plotly.express as px
import gspread
from google.oauth2.service_account import Credentials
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
    f"Conexão privada via Google Sheets (3 min) • Última leitura: {datetime.now().strftime('%H:%M:%S')}"
)


@st.cache_resource
def conectar_gspread():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets.readonly",
        "https://www.googleapis.com/auth/drive.readonly",
    ]
    creds = Credentials.from_service_account_info(
        dict(st.secrets["gcp_service_account"]), scopes=scopes
    )
    return gspread.authorize(creds)


@st.cache_data(ttl=180)
def ler_abas_planilha(sheet_id: str):
    gc = conectar_gspread()
    sh = gc.open_by_key(sheet_id)
    dados = {}
    for ws in sh.worksheets():
        valores = ws.get_all_values()
        if valores:
            dados[ws.title] = pd.DataFrame(valores)
    return dados


sheet_id = st.secrets.get("sheet_id", "")

if not sheet_id or "gcp_service_account" not in st.secrets:
    st.warning(
        "Configure `sheet_id` e `[gcp_service_account]` em Manage app > Settings > Secrets."
    )
    st.stop()

try:
    abas = ler_abas_planilha(sheet_id)
except Exception as e:
    st.error(f"Erro ao ler a planilha: {e}")
    st.stop()

with st.sidebar:
    st.header("📑 Abas da Planilha")
    aba_selecionada = st.selectbox("Escolher aba", list(abas.keys()))

df_aba = abas[aba_selecionada]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Abas Carregadas", str(len(abas)))
c2.metric("Aba Atual", aba_selecionada)
c3.metric("Linhas Lidas", str(len(df_aba)))
c4.metric("Sync", "3 min")

st.divider()
st.dataframe(df_aba, use_container_width=True)
