import unicodedata
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="Meu Controle Financeiro", page_icon="💰", layout="wide")

# CSS para cards compactos e legíveis sem cortar números com "..."
st.markdown(
    """
    <style>
    .card-kpi {
        background-color: #181a1f;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px;
        padding: 14px 16px;
        margin-bottom: 8px;
    }
    .card-label {
        font-size: 0.82rem;
        color: #9ca3af;
        margin-bottom: 6px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .card-value {
        font-size: 1.45rem;
        font-weight: 700;
        color: #f9fafb;
        line-height: 1.2;
        white-space: nowrap;
    }
    .card-sub {
        font-size: 0.78rem;
        color: #60a5fa;
        margin-top: 6px;
        white-space: nowrap;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def render_kpi(col, label, value, sub=None):
    sub_html = f'<div class="card-sub">{sub}</div>' if sub else ""
    col.markdown(
        f"""
        <div class="card-kpi">
            <div class="card-label" title="{label}">{label}</div>
            <div class="card-value">{value}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def normalizar(texto: str) -> str:
    txt = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode("ascii")
    return " ".join(txt.lower().strip().split())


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

st_autorefresh(interval=180 * 1000, key="auto_refresh_3min")

with st.sidebar:
    if st.button("Sair / Bloquear", use_container_width=True):
        st.session_state["autenticado"] = False
        st.rerun()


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


def limpar_numero(val):
    if val is None:
        return 0.0
    s = (
        str(val)
        .replace("R$", "")
        .replace("%", "")
        .replace("\xa0", "")
        .strip()
    )
    if not s or s in ("#N/A", "#DIV/0!", "-", "nan", "None", "#REF!", "#VALUE!"):
        return 0.0
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def buscar_valor_por_rotulo(df: pd.DataFrame, rotulos: list[str]) -> float:
    alvos = [normalizar(r) for r in rotulos]
    for r in range(len(df)):
        for c in range(len(df.columns)):
            cel = normalizar(df.iat[r, c])
            if not cel:
                continue
            if cel in alvos or any(a in cel for a in alvos):
                # 1) Procura à direita na mesma linha
                for col_offset in (1, 2):
                    if c + col_offset < len(df.columns):
                        txt_dir = str(df.iat[r, c + col_offset]).strip()
                        if txt_dir:
                            return limpar_numero(txt_dir)
                # 2) Procura logo abaixo na mesma coluna (caso de cabeçalho sobre valor)
                if r + 1 < len(df):
                    txt_baixo = str(df.iat[r + 1, c]).strip()
                    if txt_baixo:
                        return limpar_numero(txt_baixo)
    return 0.0


def extrair_bloco_horizontal(df: pd.DataFrame, nome_linha: str) -> pd.DataFrame:
    alvo = normalizar(nome_linha)
    for r in range(len(df)):
        for c in range(len(df.columns)):
            if normalizar(df.iat[r, c]) == alvo:
                itens = []
                for col in range(c + 1, len(df.columns)):
                    nome_item = str(df.iat[r - 1, col]).strip() if r - 1 >= 0 else ""
                    val_item = limpar_numero(df.iat[r, col])
                    if nome_item and normalizar(nome_item) not in ("nan", "none"):
                        itens.append({"Item": nome_item, "Valor": val_item})
                return pd.DataFrame(itens)
    return pd.DataFrame(columns=["Item", "Valor"])


def extrair_tabela_ativos(df: pd.DataFrame) -> pd.DataFrame:
    for r in range(len(df)):
        linha_vals = [str(x).strip() for x in df.iloc[r].tolist()]
        if "Ativo" in linha_vals and "qnt" in linha_vals:
            start_col = linha_vals.index("Ativo")
            headers = []
            cols_idx = []
            for idx in range(start_col, len(linha_vals)):
                h = linha_vals[idx]
                if h:
                    headers.append(h)
                    cols_idx.append(idx)
            linhas = []
            for rr in range(r + 1, len(df)):
                ativo = str(df.iat[rr, start_col]).strip()
                if not ativo or normalizar(ativo) in ("total", "nan", "none"):
                    if linhas:
                        break
                    continue
                row_dict = {}
                for h, idx in zip(headers, cols_idx):
                    row_dict[h] = df.iat[rr, idx]
                linhas.append(row_dict)
            return pd.DataFrame(linhas)
    return pd.DataFrame()


def extrair_rentabilidade(df: pd.DataFrame) -> pd.DataFrame:
    for r in range(len(df)):
        linha_vals = [normalizar(x) for x in df.iloc[r].tolist()]
        if "mes" in linha_vals and "carteira" in linha_vals:
            mes_idx = linha_vals.index("mes")
            candidatos = ["guepardo master", "ibovespa", "carteira", "sp500"]
            col_map = {}
            for nome in candidatos:
                for idx in range(mes_idx, len(linha_vals)):
                    if nome in linha_vals[idx]:
                        col_map[nome.title()] = idx
                        break
            dados_mes = []
            for rr in range(r + 1, len(df)):
                mes = str(df.iat[rr, mes_idx]).strip()
                if not mes:
                    break
                registro = {"Mês": mes}
                for nome, idx in col_map.items():
                    registro[nome] = limpar_numero(df.iat[rr, idx])
                dados_mes.append(registro)
                if normalizar(mes) in ("no ano", "ano", "total"):
                    break
            return pd.DataFrame(dados_mes)
    return pd.DataFrame()


st.title("💰 Controle Financeiro & Patrimônio")
st.caption(
    f"Sincronização automática com Google Sheets (3 min) • Última leitura: {datetime.now().strftime('%H:%M:%S')}"
)

sheet_id = st.secrets.get("sheet_id", "")
if not sheet_id or "gcp_service_account" not in st.secrets:
    st.warning("Configure `sheet_id` e `[gcp_service_account]` nos Secrets.")
    st.stop()

try:
    abas = ler_abas_planilha(sheet_id)
except Exception as e:
    st.error(f"Erro ao ler a planilha: {e}")
    st.stop()

with st.sidebar:
    st.header("📑 Navegação")
    aba_base = st.selectbox(
        "Aba principal",
        options=list(abas.keys()),
        index=list(abas.keys()).index("DRE") if "DRE" in abas else 0,
    )

df_dre = abas[aba_base]

# --- CARDS DE TOPO ---
total_liquido = buscar_valor_por_rotulo(df_dre, ["Total Liquido", "Total Líquido"])
total_bruto_curto = buscar_valor_por_rotulo(df_dre, ["Total Bruto curto", "Total Bruto Curto"])
total_longo = buscar_valor_por_rotulo(df_dre, ["Total longo", "Total Longo"])
tlq_tbc = buscar_valor_por_rotulo(df_dre, ["Tlq/Tbc"])
tlq_tl = buscar_valor_por_rotulo(df_dre, ["Tlq/TL"])

c1, c2, c3, c4 = st.columns(4)
render_kpi(c1, "Total Líquido", f"R$ {total_liquido:,.2f}")
render_kpi(c2, "Total Bruto Curto", f"R$ {total_bruto_curto:,.2f}")
render_kpi(c3, "Total Longo", f"R$ {total_longo:,.2f}")
render_kpi(c4, "Relação Tlq / TL", f"{tlq_tl:,.2f}%", f"Tlq/Tbc: {tlq_tbc:,.2f}%")

st.divider()

aba1, aba2, aba3, aba4 = st.tabs([
    "🏦 Caixa & Investimentos",
    "📈 Carteira & Risco",
    "📉 Rentabilidade Mensal",
    "🗂️ Planilha Bruta",
])

with aba1:
    col_esq, col_dir = st.columns(2)
    with col_esq:
        st.subheader("Conta / Investimento")
        df_ci = extrair_bloco_horizontal(df_dre, "Conta/Investimento")
        if not df_ci.empty:
            df_ci_pos = df_ci[df_ci["Valor"] > 0]
            if not df_ci_pos.empty:
                fig_ci = px.pie(df_ci_pos, values="Valor", names="Item", hole=0.45)
                fig_ci.update_layout(margin=dict(t=20, b=20, l=0, r=0))
                st.plotly_chart(fig_ci, use_container_width=True)
            st.dataframe(df_ci, use_container_width=True, hide_index=True)
        else:
            st.info("Bloco 'Conta/Investimento' não encontrado nesta aba.")

    with col_dir:
        st.subheader("Conta / Caixa")
        df_cx = extrair_bloco_horizontal(df_dre, "Conta/Caixa")
        if not df_cx.empty:
            df_cx_pos = df_cx[df_cx["Valor"] > 0]
            if not df_cx_pos.empty:
                fig_cx = px.pie(df_cx_pos, values="Valor", names="Item", hole=0.45)
                fig_cx.update_layout(margin=dict(t=20, b=20, l=0, r=0))
                st.plotly_chart(fig_cx, use_container_width=True)
            st.dataframe(df_cx, use_container_width=True, hide_index=True)
        else:
            st.info("Bloco 'Conta/Caixa' não encontrado nesta aba.")

with aba2:
    st.subheader("Posições da Carteira")
    df_ativos = extrair_tabela_ativos(df_dre)
    if not df_ativos.empty:
        st.dataframe(df_ativos, use_container_width=True, hide_index=True)
    else:
        st.info("Tabela de ativos não localizada na aba selecionada.")

    st.subheader("Indicadores de Risco e Retorno")
    vol_anual = buscar_valor_por_rotulo(df_dre, ["Volatilidade Anualizada"])
    ret_anual = buscar_valor_por_rotulo(df_dre, ["Retorno Anualizado"])
    sharpe = buscar_valor_por_rotulo(df_dre, ["Indice de Sharpe", "Índice de Sharpe"])
    sortino = buscar_valor_por_rotulo(df_dre, ["Sortino"])
    alpha = buscar_valor_por_rotulo(df_dre, ["Alpha"])

    m1, m2, m3, m4, m5 = st.columns(5)
    render_kpi(m1, "Vol. Anualizada", f"{vol_anual:,.3f}%")
    render_kpi(m2, "Retorno Anualizado", f"{ret_anual:,.2f}%")
    render_kpi(m3, "Índice de Sharpe", f"{sharpe:,.2f}")
    render_kpi(m4, "Sortino", f"{sortino:,.2f}")
    render_kpi(m5, "Alpha", f"{alpha:,.2f}%")

with aba3:
    st.subheader("Comparativo Mensal de Rentabilidade (%)")
    df_rent = extrair_rentabilidade(df_dre)
    if not df_rent.empty:
        df_meses = df_rent[~df_rent["Mês"].str.lower().isin(["no ano", "ano", "total"])]
        cols_plot = [c for c in df_meses.columns if c != "Mês"]
        if not df_meses.empty and cols_plot:
            fig_r = go.Figure()
            for col in cols_plot:
                fig_r.add_trace(
                    go.Scatter(
                        x=df_meses["Mês"],
                        y=df_meses[col],
                        mode="lines+markers",
                        name=col,
                    )
                )
            fig_r.update_layout(
                yaxis_title="Rentabilidade (%)",
                xaxis_title="Mês",
                hovermode="x unified",
                margin=dict(t=20, b=20, l=0, r=0),
            )
            st.plotly_chart(fig_r, use_container_width=True)
        st.dataframe(df_rent, use_container_width=True, hide_index=True)
    else:
        st.info("Tabela de rentabilidade não localizada na aba selecionada.")

with aba4:
    st.subheader(f"Dados brutos — {aba_base}")
    st.dataframe(df_dre, use_container_width=True)
