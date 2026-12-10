from __future__ import annotations

import os
from datetime import date, timedelta
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import oracle_web


st.set_page_config(
    page_title="Mercado360 · BI Financeiro",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

NAV_PAGES = [
    "Dashboard Geral",
    "Fluxo de Caixa Gerencial — Método Direto",
    "Fluxo de Caixa Gráfica",
    "DRE Analítico",
    "DRE Gráfica",
    "A Pagar e Receber",
    "Inconsistências Financeiras",
]
COLORS = {"navy": "#1d3b63", "teal": "#117a72", "orange": "#e47700", "red": "#c63f17", "blue": "#789abd"}

st.markdown(
    """
    <style>
    .stApp { background:#f3f6fa; color:#22344a; }
    [data-testid="stSidebar"] { background:#edf2f8; border-right:1px solid #d8e0ea; }
    [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2 { color:#1d3b63; }
    .page-title { background:#1d3b63; color:white; padding:18px 22px; border-radius:8px 8px 0 0; }
    .page-subtitle { background:#117a72; color:white; padding:8px 22px; border-radius:0 0 8px 8px; margin-bottom:16px; }
    .kpi-card { background:#fff; border:1px solid #d9e1ea; border-left:5px solid var(--accent); border-radius:8px; padding:14px 16px; min-height:112px; box-shadow:0 2px 7px #182d4510; }
    .kpi-label { color:#66768a; font-size:12px; font-weight:700; text-transform:uppercase; letter-spacing:.02em; }
    .kpi-value { color:#1d3b63; font-size:27px; line-height:1.25; font-weight:750; margin:7px 0 3px; }
    .kpi-detail { color:#77879a; font-size:12px; }
    .section-note { color:#62748b; font-size:13px; }
    [data-testid="stForm"] { border:0; padding:0; }
    .login-kicker { color:#216b5d; font-size:12px; font-weight:750; letter-spacing:.12em; text-transform:uppercase; text-align:center; }
    .login-title { color:#29353a; font-size:28px; font-weight:750; margin:.25rem 0 .35rem; text-align:center; }
    .login-subtitle { color:#707a78; margin-bottom:1.2rem; text-align:center; }
    .login-help { color:#707a78; font-size:12px; text-align:center; margin-top:1rem; }
    [data-testid="stFormSubmitButton"] button { background:#216b5d; color:#fff; border:0; min-height:42px; }
    [data-testid="stFormSubmitButton"] button:hover { background:#18584d; color:#fff; }
    </style>
    """,
    unsafe_allow_html=True,
)


def brl(value) -> str:
    try:
        n = float(value or 0)
    except (TypeError, ValueError):
        n = 0.0
    sign = "−" if n < 0 else ""
    n = abs(n)
    if n >= 1_000_000:
        return f"{sign}R$ {n / 1_000_000:,.2f} mi".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{sign}R$ {n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def card(label: str, value: str, detail: str, color: str):
    st.markdown(
        f'<div class="kpi-card" style="--accent:{color}">'
        f'<div class="kpi-label">{escape(label)}</div>'
        f'<div class="kpi-value">{escape(value)}</div>'
        f'<div class="kpi-detail">{escape(detail)}</div></div>',
        unsafe_allow_html=True,
    )


def render_login():
    saved = oracle_web.load_saved_config()
    if saved and not st.session_state.get("oracle_cfg"):
        st.session_state.oracle_cfg = saved
    config = st.session_state.get("oracle_cfg") or saved
    st.markdown("<style>[data-testid='stSidebar'],[data-testid='stSidebarCollapsedControl']{display:none!important}</style>", unsafe_allow_html=True)
    left, center, right = st.columns([1, 1.05, 1])
    with center:
        with st.container(border=True):
            action = st.session_state.get("login_action", "login")
            if action == "login":
                st.markdown('<div class="login-kicker">MERCADO360 · BI FINANCEIRO</div>', unsafe_allow_html=True)
                st.markdown('<div class="login-title">Entre na sua conta</div>', unsafe_allow_html=True)
                st.markdown('<div class="login-subtitle">Acesse com o mesmo usuário e senha do App Gestão.</div>', unsafe_allow_html=True)
                if st.session_state.get("login_feedback"):
                    st.success(st.session_state.pop("login_feedback"))
                with st.form("app_gestao_login"):
                    user = st.text_input("Usuário", autocomplete="username")
                    password = st.text_input("Senha numérica", type="password", autocomplete="current-password")
                    submitted = st.form_submit_button("Entrar", type="primary", width="stretch")
                if submitted:
                    if not config:
                        st.error("Configure e valide a conexão Oracle abaixo antes de entrar.")
                    elif not user.strip() or not password:
                        st.error("Informe usuário e senha.")
                    else:
                        try:
                            with st.spinner("Validando seu acesso..."):
                                account = oracle_web.authenticate_app_user(config, user, password)
                            if not account:
                                st.error("Usuário ou senha inválidos.")
                            else:
                                st.session_state.auth_user = account
                                st.session_state.oracle_cfg = config
                                st.session_state.pop("login_error", None)
                                st.rerun()
                        except Exception as exc:
                            message = str(exc)
                            if "ORA-00942" in message:
                                message = "A autenticação central ainda não foi preparada. Entre no App Gestão para configurar o acesso compartilhado ou consulte o administrador."
                            st.session_state.login_error = message
                if st.session_state.get("login_error"):
                    st.error(st.session_state.login_error)
                actions = st.columns(2)
                if actions[0].button("Esqueci minha senha", width="stretch"):
                    st.session_state.login_action = "recover"
                    st.rerun()
                if actions[1].button("Trocar senha", width="stretch"):
                    st.session_state.login_action = "change"
                    st.rerun()
                st.markdown('<div class="login-help">Acesso compartilhado com o App Gestão · Senha mantida somente durante a sessão</div>', unsafe_allow_html=True)
            else:
                password_action_page(config, action)
        if not config:
            st.info("A conexão Oracle é carregada da configuração do App Gestão. Configure o banco no App Gestão neste computador e abra o BI novamente.")


def password_action_page(config, action):
    if action == "change":
        st.markdown('<div class="login-title">Trocar senha</div>', unsafe_allow_html=True)
        st.markdown('<div class="login-subtitle">Use sua senha atual da conta do App Gestão.</div>', unsafe_allow_html=True)
        with st.form("change_app_password"):
            user = st.text_input("Usuário", key="change_user")
            current = st.text_input("Senha atual", type="password", key="change_current")
            new = st.text_input("Nova senha numérica (6 a 12 dígitos)", type="password", key="change_new")
            confirm = st.text_input("Confirmar nova senha", type="password", key="change_confirm")
            submit = st.form_submit_button("Salvar nova senha", type="primary", width="stretch")
        if submit:
            if not config:
                st.error("Configure e valide a conexão Oracle antes de continuar.")
            elif new != confirm:
                st.error("As senhas não coincidem.")
            else:
                try:
                    if oracle_web.change_app_user_password(config, user, current, new):
                        st.session_state.login_feedback = "Senha alterada. Entre com a nova senha."
                        st.session_state.login_action = "login"
                        st.rerun()
                    else:
                        st.error("Usuário ou senha atual inválidos.")
                except Exception as exc:
                    st.error(str(exc))
    else:
        st.markdown('<div class="login-title">Recuperar senha</div>', unsafe_allow_html=True)
        st.markdown('<div class="login-subtitle">Enviaremos um código ao e-mail cadastrado no App Gestão.</div>', unsafe_allow_html=True)
        if not st.session_state.get("recovery_requested"):
            with st.form("request_app_password_reset"):
                user = st.text_input("Usuário", key="recover_user")
                email = st.text_input("E-mail cadastrado", key="recover_email")
                send = st.form_submit_button("Enviar código", type="primary", width="stretch")
            if send:
                if not config:
                    st.error("Configure e valide a conexão Oracle antes de continuar.")
                else:
                    try:
                        with st.spinner("Processando a solicitação..."):
                            oracle_web.request_app_password_reset(config, user, email)
                        st.session_state.recovery_requested = True
                        st.success("Se os dados corresponderem a uma conta ativa, o código foi enviado ao e-mail cadastrado.")
                    except Exception:
                        st.error("Não foi possível enviar o código. Confira o SMTP configurado no App Gestão ou contate o administrador.")
        else:
            with st.form("complete_app_password_reset"):
                username = st.text_input("Usuário", key="reset_user")
                code = st.text_input("Código recebido por e-mail", key="reset_code", max_chars=6)
                new = st.text_input("Nova senha numérica (6 a 12 dígitos)", type="password", key="reset_new")
                confirm = st.text_input("Confirmar nova senha", type="password", key="reset_confirm")
                reset = st.form_submit_button("Salvar nova senha", type="primary", width="stretch")
            if reset:
                if not config:
                    st.error("Configure e valide a conexão Oracle antes de continuar.")
                elif new != confirm:
                    st.error("As senhas não coincidem.")
                else:
                    try:
                        if oracle_web.complete_app_password_reset(config, username, code, new):
                            st.session_state.login_feedback = "Senha alterada. Entre com a nova senha."
                            st.session_state.pop("recovery_requested", None)
                            st.session_state.login_action = "login"
                            st.rerun()
                        else:
                            st.error("Código inválido, expirado ou excedeu o limite de tentativas.")
                    except Exception as exc:
                        st.error(str(exc))
    if st.button("Voltar ao login", width="stretch"):
        st.session_state.pop("recovery_requested", None)
        st.session_state.login_action = "login"
        st.rerun()


def page_header(title: str, sub: str):
    st.markdown(f'<div class="page-title"><h1 style="margin:0">{escape(title)}</h1></div>'
                f'<div class="page-subtitle">{escape(sub)}</div>', unsafe_allow_html=True)


def month_label(value) -> str:
    month_names = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
    stamp = pd.Timestamp(value)
    return f"{month_names[stamp.month - 1]}/{stamp.year % 100:02d}"


def prepare_summary(frame: pd.DataFrame) -> pd.DataFrame:
    data = frame.copy()
    for column in ("TIPO_CONTA", "TIPO_PARCEIRO", "VALOR", "QUANTIDADE", "VALOR_ATRASO_30D", "QTD_ATRASO_30D"):
        if column in data:
            data[column] = pd.to_numeric(data[column], errors="coerce").fillna(0)
    data["MES_CAIXA"] = pd.to_datetime(data["MES_CAIXA"], errors="coerce")
    data["QUITADO"] = data["FLG_QUITADO"].astype(str).str.upper().eq("S")
    data["ASSINADO"] = data["VALOR"].where(data["TIPO_CONTA"].eq(1), -data["VALOR"])
    data["RECEBIMENTO"] = data["VALOR"].where(data["TIPO_CONTA"].eq(1), 0)
    data["PAGAMENTO"] = data["VALOR"].where(data["TIPO_CONTA"].eq(0), 0)
    data["COMPRA"] = data["VALOR"].where(data["TIPO_CONTA"].eq(0) & data["TIPO_PARCEIRO"].eq(1), 0)
    data["DESPESA"] = data["VALOR"].where(data["TIPO_CONTA"].eq(0) & ~data["TIPO_PARCEIRO"].eq(1), 0)
    data["ATRASO_PAGAMENTO"] = data["VALOR_ATRASO_30D"].where(data["TIPO_CONTA"].eq(0), 0)
    data["CATEGORIA"] = data["DES_CATEGORIA"].fillna("Sem categoria").replace("", "Sem categoria")
    data["FLUXO"] = data["TIPO_FLUXO"].fillna("Sem classificação").astype(str)
    return data


def monthly_summary(data: pd.DataFrame, *, realized_only=True) -> pd.DataFrame:
    source = data[data["QUITADO"]] if realized_only else data
    metrics = ["RECEBIMENTO", "PAGAMENTO", "ASSINADO", "COMPRA", "DESPESA", "ATRASO_PAGAMENTO"]
    grouped = source.groupby("MES_CAIXA", dropna=True)[metrics].sum().reset_index()
    return grouped.sort_values("MES_CAIXA")


def plot_line_bar(monthly: pd.DataFrame, title: str):
    if monthly.empty:
        st.info("Sem dados para o período selecionado.")
        return
    labels = [month_label(v) for v in monthly["MES_CAIXA"]]
    fig = go.Figure()
    fig.add_bar(x=labels, y=monthly["RECEBIMENTO"] / 1e6, name="Recebimentos", marker_color=COLORS["teal"], text=[brl(v) for v in monthly["RECEBIMENTO"]], textposition="outside", cliponaxis=False)
    fig.add_bar(x=labels, y=monthly["PAGAMENTO"] / 1e6, name="Pagamentos", marker_color=COLORS["red"], text=[brl(v) for v in monthly["PAGAMENTO"]], textposition="outside", cliponaxis=False)
    fig.add_scatter(x=labels, y=monthly["ASSINADO"] / 1e6, name="Fluxo líquido", mode="lines+markers+text", line={"color": COLORS["navy"], "width": 3}, text=[brl(v) for v in monthly["ASSINADO"]], textposition="top center", yaxis="y2")
    fig.update_layout(barmode="group", height=365, margin={"l": 12, "r": 24, "t": 50, "b": 15}, title=title,
                      legend={"orientation": "h", "y": -0.2}, yaxis={"title": "R$ milhões", "gridcolor": "#e4e9ef"},
                      yaxis2={"overlaying": "y", "side": "right", "showgrid": False, "title": "Fluxo líquido"},
                      plot_bgcolor="white", paper_bgcolor="white", font={"family": "Segoe UI, Arial, sans-serif", "color": COLORS["navy"]})
    st.plotly_chart(fig, width="stretch")


def _bar_by_category(frame: pd.DataFrame, title: str, value_column: str, color: str):
    if frame.empty:
        st.info("Sem dados para o período selecionado.")
        return
    top = frame.groupby("CATEGORIA", dropna=False)[value_column].sum().nlargest(8).sort_values()
    if top.empty:
        st.info("Sem dados classificados no período.")
        return
    fig = go.Figure(go.Bar(x=top.values / 1e6, y=top.index.astype(str), orientation="h", marker_color=color,
                           text=[brl(v) for v in top.values], textposition="outside", cliponaxis=False))
    fig.update_layout(title=title, height=max(300, len(top) * 38), margin={"l": 8, "r": 88, "t": 46, "b": 12},
                      xaxis_title="R$ milhões", plot_bgcolor="white", paper_bgcolor="white",
                      font={"family": "Segoe UI, Arial, sans-serif", "color": COLORS["navy"]})
    st.plotly_chart(fig, width="stretch")


def render_dashboard(frame: pd.DataFrame, start, end, store_label, config, stores):
    page_header("Painel Executivo — Fluxo de Caixa", f"{store_label} | Oracle | Realizado por DTA_PGTO | {start:%d/%m/%Y} a {end:%d/%m/%Y}")
    data = prepare_summary(frame)
    paid = data[data["QUITADO"]]
    receipts = float(paid["RECEBIMENTO"].sum())
    payments = float(paid["PAGAMENTO"].sum())
    purchases = float(paid["COMPRA"].sum())
    expenses = float(paid["DESPESA"].sum())
    net = float(paid["ASSINADO"].sum())
    gross_margin = receipts - purchases
    overdue_open = oracle_web.load_payables_receivables(config, start, end, stores)
    overdue_open = overdue_open[(overdue_open["FLG_QUITADO"].astype(str).str.upper() == "N") & (overdue_open["FLG_VENCIDO"].astype(str).str.upper() == "S")]
    payable_late = pd.to_numeric(overdue_open.loc[pd.to_numeric(overdue_open["TIPO_CONTA"], errors="coerce").eq(0), "VALOR"], errors="coerce").fillna(0).sum()
    receivable_late = pd.to_numeric(overdue_open.loc[pd.to_numeric(overdue_open["TIPO_CONTA"], errors="coerce").eq(1), "VALOR"], errors="coerce").fillna(0).sum()
    next30 = oracle_web.load_next_30_days(config, stores)
    next_receivable = pd.to_numeric(next30.loc[pd.to_numeric(next30["TIPO_CONTA"], errors="coerce").eq(1), "VALOR"], errors="coerce").sum()
    next_payable = pd.to_numeric(next30.loc[pd.to_numeric(next30["TIPO_CONTA"], errors="coerce").eq(0), "VALOR"], errors="coerce").sum()
    metrics = [
        ("Recebimentos no período", brl(receipts), f"{int(paid.loc[paid['TIPO_CONTA'].eq(1), 'QUANTIDADE'].sum()):,} títulos quitados", COLORS["teal"]),
        ("Pagamentos no período", brl(payments), f"{brl(purchases)} para fornecedores de mercadorias", COLORS["red"]),
        ("Fluxo de caixa líquido", brl(net), "Recebimentos menos pagamentos quitados", COLORS["navy"]),
        ("Margem de caixa bruta", f"{(gross_margin / receipts * 100 if receipts else 0):.1f}%", f"{brl(gross_margin)} após pagamentos a fornecedores", COLORS["teal"]),
        ("Geração operacional", brl(net), "Fluxo líquido realizado no período", COLORS["orange"]),
        ("Acumulado do período", brl(net), "Saldo inicial não disponível na view", COLORS["blue"]),
        ("Compras ÷ recebimentos", f"{(purchases / receipts * 100 if receipts else 0):.1f}%", "Pagamentos a fornecedores / recebimentos", COLORS["orange"]),
        ("Despesas ÷ recebimentos", f"{(expenses / receipts * 100 if receipts else 0):.1f}%", "Pagamentos a outros parceiros / recebimentos", COLORS["red"]),
        ("Pagamentos com +30 dias", brl(float(paid["ATRASO_PAGAMENTO"].sum())), "Atraso calculado entre vencimento e DTA_PGTO", COLORS["red"]),
        ("A pagar vencido em aberto", brl(payable_late), "Na data de corte do Oracle", COLORS["orange"]),
        ("A receber vencido em aberto", brl(receivable_late), "Na data de corte do Oracle", COLORS["blue"]),
        ("Próximos 30 dias (líquido)", brl(next_receivable - next_payable), f"Receber {brl(next_receivable)} · Pagar {brl(next_payable)}", COLORS["navy"]),
    ]
    for offset in (0, 6):
        cols = st.columns(6, gap="medium")
        for col, metric in zip(cols, metrics[offset:offset + 6]):
            with col:
                card(*metric)
    monthly = monthly_summary(data)
    first, second = st.columns([1.5, 1], gap="medium")
    with first, st.container(border=True):
        plot_line_bar(monthly, "Recebimentos × pagamentos × fluxo líquido (R$ mi)")
    with second, st.container(border=True):
        st.subheader("Pagamentos em atraso acima de 30 dias")
        if monthly.empty:
            st.info("Sem movimentos no período.")
        else:
            labels = [month_label(v) for v in monthly["MES_CAIXA"]]
            late = monthly["ATRASO_PAGAMENTO"]
            cumulative = monthly["ASSINADO"].cumsum()
            fig = go.Figure()
            fig.add_bar(x=labels, y=monthly["ASSINADO"] / 1e6, name="Fluxo líquido realizado", marker_color=COLORS["navy"])
            fig.add_bar(x=labels, y=-late / 1e6, name="Pagamentos quitados com +30 dias", marker_color=COLORS["blue"])
            fig.add_scatter(x=labels, y=cumulative / 1e6, name="Fluxo acumulado", mode="lines+markers+text", line={"color": COLORS["orange"], "width": 3}, text=[brl(v) for v in cumulative], textposition="top center", yaxis="y2")
            fig.update_layout(barmode="group", height=330, margin={"l": 10, "r": 18, "t": 40, "b": 12},
                              legend={"orientation": "h", "y": -0.24}, yaxis={"title": "R$ milhões", "gridcolor": "#e4e9ef"},
                              yaxis2={"overlaying": "y", "side": "right", "showgrid": False},
                              plot_bgcolor="white", paper_bgcolor="white", font={"family": "Segoe UI, Arial, sans-serif", "color": COLORS["navy"]})
            st.plotly_chart(fig, width="stretch")
    paid_data = paid.copy()
    left, right = st.columns(2, gap="medium")
    with left, st.container(border=True):
        _bar_by_category(paid_data[paid_data["TIPO_CONTA"].eq(1)], "Composição dos recebimentos no período", "RECEBIMENTO", COLORS["teal"])
    with right, st.container(border=True):
        _bar_by_category(paid_data[paid_data["TIPO_CONTA"].eq(0)], "Composição dos pagamentos no período", "PAGAMENTO", COLORS["red"])
    left, right = st.columns(2, gap="medium")
    with left, st.container(border=True):
        st.subheader("Margens de caixa (% dos recebimentos)")
        if monthly.empty or receipts == 0:
            st.info("Sem base de recebimentos no período.")
        else:
            labels = [month_label(v) for v in monthly["MES_CAIXA"]]
            fig = go.Figure()
            denominator = monthly["RECEBIMENTO"].where(monthly["RECEBIMENTO"].ne(0))
            fig.add_scatter(x=labels, y=(monthly["RECEBIMENTO"] - monthly["COMPRA"]) / denominator * 100, name="Margem bruta de caixa", mode="lines+markers", line={"color": COLORS["teal"], "width": 3})
            fig.add_scatter(x=labels, y=monthly["ASSINADO"] / denominator * 100, name="Geração operacional", mode="lines+markers", line={"color": COLORS["navy"], "width": 3})
            fig.update_layout(height=320, yaxis_title="Percentual", margin={"l": 12, "r": 12, "t": 40, "b": 12}, legend={"orientation": "h", "y": -0.24}, plot_bgcolor="white", paper_bgcolor="white", font={"family": "Segoe UI, Arial, sans-serif", "color": COLORS["navy"]})
            st.plotly_chart(fig, width="stretch")
    with right, st.container(border=True):
        st.subheader("Top 10 credores — pagamentos no período")
        suppliers = paid_data[(paid_data["TIPO_CONTA"].eq(0)) & (paid_data["TIPO_PARCEIRO"].eq(1))]
        top = suppliers.groupby("DES_PARCEIRO", dropna=False)["PAGAMENTO"].sum().nlargest(10).sort_values()
        if top.empty:
            st.info("Sem pagamentos a fornecedores no período.")
        else:
            fig = go.Figure(go.Bar(x=top.values / 1e6, y=top.index.fillna("Sem identificação").astype(str), orientation="h", marker_color=COLORS["navy"], text=[brl(v) for v in top.values], textposition="outside", cliponaxis=False))
            fig.update_layout(height=max(300, 32 * len(top)), margin={"l": 12, "r": 82, "t": 36, "b": 10}, xaxis_title="R$ milhões", plot_bgcolor="white", paper_bgcolor="white", font={"family": "Segoe UI, Arial, sans-serif", "color": COLORS["navy"]})
            st.plotly_chart(fig, width="stretch")


def render_direct_cashflow(frame: pd.DataFrame, start, end, store_label):
    page_header("Fluxo de Caixa Gerencial — Método Direto", f"{store_label} | {start:%d/%m/%Y} a {end:%d/%m/%Y} | Valores realizados por DTA_PGTO")
    data = prepare_summary(frame)
    paid = data[data["QUITADO"]].copy()
    monthly = monthly_summary(data)
    plot_line_bar(monthly, "Entradas e saídas realizadas por mês (R$ mi)")
    paid["Grupo"] = paid["TIPO_CONTA"].map({1: "RECEBIMENTOS", 0: "PAGAMENTOS"}).fillna("NÃO CLASSIFICADO")
    detail = paid.groupby(["Grupo", "FLUXO", "CATEGORIA"], dropna=False).agg(
        Títulos=("QUANTIDADE", "sum"), Valor=("VALOR", "sum"),
    ).reset_index()
    detail["Valor assinado"] = detail["Valor"].where(detail["Grupo"].eq("RECEBIMENTOS"), -detail["Valor"])
    detail = detail.sort_values(["Grupo", "FLUXO", "Valor"], ascending=[True, True, False])
    st.subheader("Movimentação por categoria e classificação do Solidus")
    st.dataframe(detail.rename(columns={"FLUXO": "Tipo de fluxo", "CATEGORIA": "Categoria", "Títulos": "Títulos", "Valor": "Valor bruto", "Valor assinado": "Valor no fluxo"}), width="stretch", hide_index=True, height=480,
                 column_config={"Valor bruto": st.column_config.NumberColumn(format="R$ %.2f"), "Valor no fluxo": st.column_config.NumberColumn(format="R$ %.2f")})
    st.download_button("Baixar CSV", detail.to_csv(index=False).encode("utf-8-sig"), file_name="fluxo_gerencial_oracle.csv", mime="text/csv")
    st.caption("Conciliação por data de pagamento efetiva (DTA_PGTO). Os grupos seguem a classificação disponível na categoria do Solidus.")


def render_cash_graph(frame: pd.DataFrame, start, end, store_label):
    page_header("Fluxo de Caixa Gráfica", f"{store_label} | {start:%d/%m/%Y} a {end:%d/%m/%Y}")
    data = prepare_summary(frame)
    monthly = monthly_summary(data)
    plot_line_bar(monthly, "Recebimentos × pagamentos × fluxo líquido (R$ mi)")
    if monthly.empty:
        return
    cumulative = monthly["ASSINADO"].cumsum()
    fig = go.Figure(go.Scatter(x=[month_label(v) for v in monthly["MES_CAIXA"]], y=cumulative / 1e6, mode="lines+markers+text", text=[brl(v) for v in cumulative], textposition="top center", line={"color": COLORS["orange"], "width": 3}, name="Fluxo acumulado"))
    fig.update_layout(title="Fluxo líquido acumulado no período", height=320, yaxis_title="R$ milhões", margin={"l": 14, "r": 14, "t": 50, "b": 12}, plot_bgcolor="white", paper_bgcolor="white", font={"family": "Segoe UI, Arial, sans-serif", "color": COLORS["navy"]})
    st.plotly_chart(fig, width="stretch")


def render_dre_analytic(frame: pd.DataFrame, start, end, store_label):
    page_header("DRE Analítico", f"{store_label} | {start:%d/%m/%Y} a {end:%d/%m/%Y}")
    data = prepare_summary(frame)
    paid = data[data["QUITADO"]].copy()
    paid["Grupo"] = paid["TIPO_CONTA"].map({1: "RECEITAS / ENTRADAS", 0: "CUSTOS E DESPESAS / SAÍDAS"}).fillna("NÃO CLASSIFICADO")
    paid["Valor no caixa"] = paid["ASSINADO"]
    analytic = paid.groupby(["Grupo", "FLUXO", "COD_CATEGORIA", "CATEGORIA"], dropna=False).agg(
        Títulos=("QUANTIDADE", "sum"), Valor=("Valor no caixa", "sum"),
    ).reset_index().sort_values(["Grupo", "FLUXO", "Valor"], ascending=[True, True, False])
    st.caption("Demonstrativo gerencial por data de pagamento. A classificação usa TIPO_FLUXO e DES_CATEGORIA do Solidus; não é DRE contábil por competência.")
    st.dataframe(analytic.rename(columns={"FLUXO": "Tipo de fluxo", "COD_CATEGORIA": "Código", "CATEGORIA": "Categoria", "Valor": "Valor no caixa"}), width="stretch", hide_index=True, height=600,
                 column_config={"Valor no caixa": st.column_config.NumberColumn(format="R$ %.2f")})
    st.download_button("Baixar DRE analítico em CSV", analytic.to_csv(index=False).encode("utf-8-sig"), file_name="dre_gerencial_oracle.csv", mime="text/csv")


def render_dre_graph(frame: pd.DataFrame, start, end, store_label):
    page_header("DRE Gráfica", f"{store_label} | {start:%d/%m/%Y} a {end:%d/%m/%Y}")
    data = prepare_summary(frame)
    paid = data[data["QUITADO"]].copy()
    if paid.empty:
        st.info("Sem lançamentos realizados no período.")
        return
    grouped = paid.groupby("CATEGORIA", dropna=False)["ASSINADO"].sum()
    grouped = grouped.loc[grouped.abs().sort_values().tail(16).index].sort_values()
    grouped = grouped[grouped != 0]
    colors = [COLORS["teal"] if value >= 0 else COLORS["red"] for value in grouped.values]
    fig = go.Figure(go.Bar(x=grouped.values / 1e6, y=grouped.index.astype(str), orientation="h", marker_color=colors, text=[brl(v) for v in grouped.values], textposition="outside", cliponaxis=False))
    fig.update_layout(title="Principais categorias de caixa (R$ mi)", height=max(360, 34 * len(grouped)), margin={"l": 12, "r": 88, "t": 50, "b": 12}, xaxis_title="R$ milhões", plot_bgcolor="white", paper_bgcolor="white", font={"family": "Segoe UI, Arial, sans-serif", "color": COLORS["navy"]})
    st.plotly_chart(fig, width="stretch")
    st.caption("Valores assinados: recebimentos positivos e pagamentos negativos. A apresentação é gerencial por categoria do Solidus.")


def render_payables_receivables(frame: pd.DataFrame, overdue_frame: pd.DataFrame, start, end, store_label):
    page_header("A Pagar e Receber", f"{store_label} | por vencimento | {start:%d/%m/%Y} a {end:%d/%m/%Y}")
    data = frame.copy()
    if data.empty:
        st.info("Não há títulos com vencimento no período selecionado.")
        return
    for column in ("TIPO_CONTA", "VALOR", "QUANTIDADE"):
        data[column] = pd.to_numeric(data[column], errors="coerce").fillna(0)
    data["MES_VENCIMENTO"] = pd.to_datetime(data["MES_VENCIMENTO"], errors="coerce")
    opened = data[data["FLG_QUITADO"].astype(str).str.upper().eq("N")]
    late = opened[opened["FLG_VENCIDO"].astype(str).str.upper().eq("S")]
    recv_open = opened.loc[opened["TIPO_CONTA"].eq(1), "VALOR"].sum()
    pay_open = opened.loc[opened["TIPO_CONTA"].eq(0), "VALOR"].sum()
    recv_late = late.loc[late["TIPO_CONTA"].eq(1), "VALOR"].sum()
    pay_late = late.loc[late["TIPO_CONTA"].eq(0), "VALOR"].sum()
    cols = st.columns(4, gap="medium")
    for col, metric in zip(cols, [
        ("A receber em aberto", brl(recv_open), "Por data de vencimento", COLORS["teal"]),
        ("A pagar em aberto", brl(pay_open), "Por data de vencimento", COLORS["red"]),
        ("A receber vencido", brl(recv_late), "Títulos ainda não quitados", COLORS["orange"]),
        ("A pagar vencido", brl(pay_late), "Títulos ainda não quitados", COLORS["blue"]),
    ]):
        with col:
            card(*metric)
    monthly = data.groupby(["MES_VENCIMENTO", "TIPO_CONTA", "FLG_QUITADO"], dropna=False)["VALOR"].sum().reset_index()
    monthly["Tipo"] = monthly["TIPO_CONTA"].map({1: "A receber", 0: "A pagar"}).fillna("Não classificado")
    monthly["Situação"] = monthly["FLG_QUITADO"].astype(str).str.upper().map({"S": "Quitado", "N": "Em aberto"}).fillna("Não informado")
    monthly["Mês"] = monthly["MES_VENCIMENTO"].map(month_label)
    pivot = monthly.pivot_table(index="Mês", columns=["Tipo", "Situação"], values="VALOR", aggfunc="sum", fill_value=0)
    fig = go.Figure()
    for (kind, status), series in pivot.items():
        fig.add_bar(x=pivot.index, y=series / 1e6, name=f"{kind} · {status}", text=[brl(v) for v in series], textposition="outside", cliponaxis=False)
    fig.update_layout(barmode="group", title="Títulos por mês de vencimento (R$ mi)", height=380, margin={"l": 12, "r": 20, "t": 48, "b": 14}, legend={"orientation": "h", "y": -0.22}, yaxis_title="R$ milhões", plot_bgcolor="white", paper_bgcolor="white", font={"family": "Segoe UI, Arial, sans-serif", "color": COLORS["navy"]})
    st.plotly_chart(fig, width="stretch")
    if not overdue_frame.empty:
        overdue = overdue_frame.copy()
        overdue["VALOR_VENCIDO"] = pd.to_numeric(overdue["VALOR_VENCIDO"], errors="coerce").fillna(0)
        overdue = overdue.sort_values("VALOR_VENCIDO", ascending=False).head(30)
        overdue["Tipo"] = overdue["TIPO_CONTA"].map({1: "A receber", 0: "A pagar"})
        overdue["Parceiro"] = overdue["DES_PARCEIRO"].fillna("Sem identificação")
        st.subheader("Maiores títulos vencidos por parceiro")
        st.dataframe(overdue[["Tipo", "Parceiro", "VALOR_VENCIDO", "QUANTIDADE"]].rename(columns={"VALOR_VENCIDO": "Valor vencido", "QUANTIDADE": "Títulos"}), width="stretch", hide_index=True, height=420,
                     column_config={"Valor vencido": st.column_config.NumberColumn(format="R$ %.2f")})
    st.caption("Aging e valores em aberto usam a data de vencimento e o status de quitação retornados pela view.")


def date_columns_ptbr(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    for column in result.columns:
        if column.startswith("DTA_"):
            result[column] = pd.to_datetime(result[column], errors="coerce").dt.strftime("%d/%m/%Y")
            result[column] = result[column].fillna("")
    return result


def sidebar_config():
    saved = oracle_web.load_saved_config()
    current = st.session_state.get("oracle_cfg") or saved
    if "oracle_values_initialized" not in st.session_state:
        st.session_state.oracle_values_initialized = True
        st.session_state.db_mode = "TNS Alias" if current and current.tns_alias else "Servidor"
        st.session_state.db_host = current.host if current else ""
        st.session_state.db_port = current.porta if current else 1521
        st.session_state.db_service = current.servico if current else ""
        st.session_state.db_user = current.usuario if current else ""
        st.session_state.db_password = current.senha if current else ""
        st.session_state.db_tns_alias = current.tns_alias if current else ""
        st.session_state.db_tns_dir = current.tns_config_dir if current else ""
        st.session_state.db_instant_client = current.instant_client if current else ""

    with st.sidebar.expander("Conexão Oracle", expanded=not bool(st.session_state.get("oracle_cfg"))):
        if saved:
            st.caption("Conexão Oracle compartilhada com o App Gestão.")
        elif current:
            st.caption("Conexão Oracle mantida apenas nesta sessão.")
        else:
            st.caption("Informe a conexão ou configure-a primeiro no App Gestão.")
        st.radio("Modo de conexão", ["Servidor", "TNS Alias"], key="db_mode", horizontal=True)
        with st.form("oracle_connect_form"):
            if st.session_state.db_mode == "Servidor":
                st.text_input("Servidor", key="db_host", placeholder="host ou IP do Oracle")
                st.number_input("Porta", min_value=1, max_value=65535, key="db_port")
                st.text_input("Service name", key="db_service")
            else:
                st.text_input("Alias TNS", key="db_tns_alias")
                st.text_input("Pasta do tnsnames.ora", key="db_tns_dir")
            st.text_input("Usuário Oracle", key="db_user")
            st.text_input("Senha Oracle", type="password", key="db_password")
            st.text_input("Pasta do Oracle Instant Client (opcional)", key="db_instant_client")
            submitted = st.form_submit_button("Conectar e validar", type="primary", width="stretch")
        if submitted:
            config = oracle_web.build_config(
                host=st.session_state.db_host,
                port=st.session_state.db_port,
                service=st.session_state.db_service,
                user=st.session_state.db_user,
                password=st.session_state.db_password,
                tns_alias=st.session_state.db_tns_alias if st.session_state.db_mode == "TNS Alias" else "",
                tns_dir=st.session_state.db_tns_dir,
                instant_client=st.session_state.db_instant_client,
            )
            try:
                with st.spinner("Validando conexão Oracle..."):
                    oracle_web.test_connection(config)
                st.session_state.oracle_cfg = config
                st.session_state.oracle_message = "Conexão Oracle validada."
                st.session_state.oracle_error = ""
            except Exception as exc:
                st.session_state.oracle_error = str(exc)
        if st.session_state.get("oracle_error"):
            st.error(st.session_state.oracle_error)
        elif st.session_state.get("oracle_cfg"):
            st.success(st.session_state.get("oracle_message", "Conectado ao Oracle."))


def sidebar_filters():
    today = date.today()
    start_default = date(today.year, 1, 1)
    stores = st.session_state.get("oracle_stores", [])
    with st.container(border=True):
        period_col, stores_col = st.columns([1, 1.5], gap="medium")
        with period_col:
            selected = st.date_input(
                "Período",
                value=(start_default, today),
                format="DD/MM/YYYY",
                key="global_period",
            )
        with stores_col:
            choice = st.multiselect(
                "Lojas",
                options=stores,
                default=stores,
                key="global_stores",
                placeholder="Selecione uma ou mais lojas",
                help="Todas as lojas disponíveis começam selecionadas. Remova as que deseja excluir da análise.",
            )
        st.caption("Filtro global · Datas em pt-BR · O realizado usa somente DTA_PGTO.")
    if isinstance(selected, (tuple, list)) and len(selected) == 2:
        start, end = selected
    elif isinstance(selected, (tuple, list)) and len(selected) == 1:
        start = end = selected[0]
    else:
        start = end = selected

    store_label = "Todas as lojas" if len(choice) == len(stores) else "Lojas " + ", ".join(choice)
    return start, end, choice, store_label


def fetch_stores(config):
    source = (getattr(config, "dsn", ""), getattr(config, "usuario", ""))
    if st.session_state.get("oracle_store_source") != source:
        st.session_state.pop("global_stores", None)
        try:
            st.session_state.oracle_stores = oracle_web.list_stores(config)
            st.session_state.oracle_store_error = ""
        except Exception as exc:
            st.session_state.oracle_stores = []
            st.session_state.oracle_store_error = str(exc)
        st.session_state.oracle_store_source = source


def render_inconsistencies(config, start, end, stores, store_label):
    page_header("Inconsistências Financeiras", f"View VW_M360_FIN_INCONSISTENCIAS | {store_label} | DTA_PGTO de {start:%d/%m/%Y} a {end:%d/%m/%Y}")
    try:
        frame = oracle_web.load_inconsistencies(config, start, end, stores)
    except Exception as exc:
        st.error(f"Não foi possível consultar VW_M360_FIN_INCONSISTENCIAS: {exc}")
        st.info("Confirme com o DBA se as views VW_M360_FIN_FLUXO_BASE e VW_M360_FIN_INCONSISTENCIAS foram instaladas e concedidas ao usuário Oracle.")
        return
    if frame.empty:
        st.success("Nenhuma divergência de datas encontrada nesse período.")
        return
    value_total = pd.to_numeric(frame["VALOR_TITULO"], errors="coerce").fillna(0).sum()
    cols = st.columns(3, gap="medium")
    with cols[0]: card("Divergências listadas", f"{len(frame):,}", "Limite de consulta: 10.000 linhas", COLORS["orange"])
    with cols[1]: card("Valor dos títulos", brl(value_total), "Soma dos títulos listados; não é perda", COLORS["navy"])
    with cols[2]: card("Maior diferença", f"{pd.to_numeric(frame['DIF_DIAS'], errors='coerce').abs().max():,.0f} dias", "Entre DTA_PGTO e DTA_QUITADA", COLORS["red"])
    view = date_columns_ptbr(frame).rename(columns={
        "NUM_REGISTRO": "Registro", "COD_LOJA": "Loja", "DES_LOJA": "Descrição loja",
        "NUM_DOCTO": "Documento", "TIPO_CONTA": "Tipo conta", "COD_CATEGORIA": "Cód. categoria",
        "DES_CATEGORIA": "Categoria", "DTA_PGTO": "Data pagamento", "DTA_QUITADA": "Data quitada",
        "DIF_DIAS": "Diferença (dias)", "DES_INCONSISTENCIA": "Inconsistência", "VALOR_TITULO": "Valor título",
    })
    st.dataframe(view, width="stretch", hide_index=True, height=520,
                 column_config={"Valor título": st.column_config.NumberColumn(format="R$ %.2f")})
    st.download_button("Baixar CSV", frame.to_csv(index=False).encode("utf-8-sig"),
                       file_name="inconsistencias_financeiras_oracle.csv", mime="text/csv")


if not st.session_state.get("auth_user"):
    render_login()
    st.stop()

account = st.session_state.auth_user
with st.sidebar:
    st.title("Mercado360 · BI Financeiro")
    st.caption(f"Acesso: {account.get('usuario', '')} · {account.get('perfil', 'Usuário')}")
    if st.session_state.get("page") not in NAV_PAGES:
        st.session_state.page = "Dashboard Geral"
    page = st.radio("Módulos", NAV_PAGES, label_visibility="collapsed", key="page")

if str(account.get("perfil", "")).strip().upper() == "ADMIN":
    sidebar_config()
else:
    if not st.session_state.get("oracle_cfg"):
        st.session_state.oracle_cfg = oracle_web.load_saved_config()
    with st.sidebar:
        st.caption("Conexão Oracle gerenciada pelo administrador.")
active_config = st.session_state.get("oracle_cfg")
if active_config:
    fetch_stores(active_config)
start, end, stores, store_label = sidebar_filters()

if st.sidebar.button("Sair da conta", width="stretch"):
    st.session_state.pop("auth_user", None)
    st.rerun()
if st.sidebar.button("Encerrar aplicativo", width="stretch"):
    os._exit(0)
st.sidebar.caption("Dados das views financeiras Oracle. A senha do usuário não é mantida após encerrar a sessão.")

if not active_config:
    st.error("A configuração Oracle não está disponível. Faça login novamente com uma conexão válida.")
elif start > end:
    st.error("A data inicial deve ser anterior ou igual à data final.")
elif not stores:
    store_error = st.session_state.get("oracle_store_error")
    if store_error:
        st.error(f"Não foi possível carregar as lojas disponíveis: {store_error}")
    else:
        st.warning("Selecione pelo menos uma loja para carregar o painel.")
elif page == "Inconsistências Financeiras":
    render_inconsistencies(active_config, start, end, stores, store_label)
else:
    try:
        with st.spinner("Carregando o relatório financeiro do Oracle..."):
            report_frame = oracle_web.load_cash_summary(active_config, start, end, stores)
        if report_frame.empty:
            page_header("Painel Executivo — Fluxo de Caixa", f"{store_label} | {start:%d/%m/%Y} a {end:%d/%m/%Y}")
            st.info("Não há movimentos no intervalo selecionado.")
        elif page == "Dashboard Geral":
            render_dashboard(report_frame, start, end, store_label, active_config, stores)
        elif page == "Fluxo de Caixa Gerencial — Método Direto":
            render_direct_cashflow(report_frame, start, end, store_label)
        elif page == "Fluxo de Caixa Gráfica":
            render_cash_graph(report_frame, start, end, store_label)
        elif page == "DRE Analítico":
            render_dre_analytic(report_frame, start, end, store_label)
        elif page == "DRE Gráfica":
            render_dre_graph(report_frame, start, end, store_label)
        elif page == "A Pagar e Receber":
            payable_frame = oracle_web.load_payables_receivables(active_config, start, end, stores)
            overdue_frame = oracle_web.load_overdue_by_partner(active_config, stores)
            render_payables_receivables(payable_frame, overdue_frame, start, end, store_label)
    except Exception as exc:
        st.error(f"Não foi possível carregar os dados do relatório: {exc}")
        st.info("Confirme se as views VW_M360_FIN_FLUXO_BASE e VW_M360_FIN_FLUXO_CAIXA foram instaladas e concedidas ao usuário Oracle.")

st.caption("Valores realizados por DTA_PGTO. Títulos em aberto usam DTA_PREVISTA_PGTO ou DTA_VENCIMENTO. As categorias seguem a classificação do Solidus.")
