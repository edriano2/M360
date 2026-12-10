"""Bridge to the Oracle connection flow used by App Gestão."""
from __future__ import annotations

import os
import secrets
import sqlite3
from datetime import date, timedelta
from pathlib import Path
import pandas as pd

import oracle


def _config_db_path() -> Path:
    custom = os.environ.get("ROTINA_DADOS")
    base = Path(custom) if custom else Path(os.environ.get("APPDATA") or Path.home()) / "RotinaEstoque"
    return base / "rotina.db"


class _ReadOnlyStore:
    """Read the shared App Gestão connection settings without migrating its DB."""

    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def texto(self, key: str, default: str = "") -> str:
        row = self.connection.execute(
            "SELECT valor FROM config WHERE chave = ?", (key,)
        ).fetchone()
        return str(row[0]) if row and row[0] is not None else default


def load_saved_config():
    path = _config_db_path()
    if not path.is_file():
        return None
    uri = path.as_uri() + "?mode=ro"
    try:
        with sqlite3.connect(uri, uri=True, timeout=3) as db:
            config = oracle.ler(_ReadOnlyStore(db))
    except (sqlite3.Error, OSError, ValueError):
        return None
    if not config.usuario or not (config.tns_alias or (config.host and config.servico)):
        return None
    return config


def build_config(*, host: str, port: int, service: str, user: str, password: str,
                 instant_client: str = "", tns_alias: str = "", tns_dir: str = ""):
    saved = oracle.ConfigOracle()
    saved.host = host.strip()
    saved.porta = int(port)
    saved.servico = service.strip()
    saved.usuario = user.strip()
    saved.senha = password
    saved.instant_client = instant_client.strip()
    saved.tns_alias = tns_alias.strip()
    saved.tns_config_dir = tns_dir.strip()
    return saved


def query_frame(config, sql: str, binds: dict | None = None) -> pd.DataFrame:
    connection = oracle.conectar(config)
    cursor = None
    try:
        cursor = connection.cursor()
        cursor.execute(sql, binds or {})
        columns = [item[0].upper() for item in cursor.description or ()]
        return pd.DataFrame.from_records(cursor.fetchall(), columns=columns)
    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


def test_connection(config) -> None:
    query_frame(config, "SELECT 1 AS CONECTADO FROM DUAL")


def authenticate_app_user(config, user: str, password: str):
    """Authenticate against the shared Oracle account store used by App Gestão."""
    from oracle_accounts import OracleAccounts

    total = query_frame(config, "SELECT COUNT(*) AS TOTAL FROM TI360_ROTINA_USUARIOS")
    if total.empty or int(total.iloc[0]["TOTAL"]) == 0:
        raise RuntimeError("Nenhuma conta do App Gestão foi cadastrada no Oracle. Crie o administrador inicial no App Gestão e tente novamente.")
    return OracleAccounts(config).autenticar_local(user, password)


def change_app_user_password(config, user: str, current: str, new: str) -> bool:
    from oracle_accounts import OracleAccounts

    return OracleAccounts(config).trocar_senha_autenticada(user, current, new)


def request_app_password_reset(config, user: str, email: str) -> bool:
    """Send a one-time reset code through the App Gestão SMTP settings."""
    from email_service import enviar
    from oracle_accounts import OracleAccounts

    code = f"{secrets.randbelow(1_000_000):06d}"
    accounts = OracleAccounts(config)
    exists = accounts.criar_codigo_recuperacao(user, email, code)
    if not exists:
        return False

    class ReadOnlySettings:
        def texto(self, key: str, default: str = "") -> str:
            path = _config_db_path()
            if not path.is_file():
                return default
            uri = path.as_uri() + "?mode=ro"
            try:
                with sqlite3.connect(uri, uri=True, timeout=3) as db:
                    row = db.execute("SELECT valor FROM config WHERE chave = ?", (key,)).fetchone()
            except sqlite3.Error:
                return default
            return str(row[0]) if row and row[0] is not None else default

    enviar(ReadOnlySettings(), email, "Código de recuperação - Mercado360 BI Financeiro",
           f"Seu código de recuperação é: {code}\n\nEle expira em 10 minutos. Se você não solicitou, ignore esta mensagem.")
    return True


def complete_app_password_reset(config, user: str, code: str, new: str) -> bool:
    from oracle_accounts import OracleAccounts

    return OracleAccounts(config).trocar_senha_com_codigo(user, code, new)


def list_stores(config) -> list[str]:
    frame = query_frame(
        config,
        """SELECT DISTINCT COD_LOJA FROM VW_M360_FIN_FLUXO_CAIXA
             WHERE NVL(FLG_INATIVO, 'N') = 'N' ORDER BY COD_LOJA""",
    )
    if frame.empty:
        return []
    return [str(value) for value in frame["COD_LOJA"].dropna().tolist()]


def _store_bind(store: str):
    try:
        return int(store)
    except (TypeError, ValueError):
        return store


def _add_store_filter(conditions: list[str], binds: dict, stores) -> None:
    if isinstance(stores, str):
        selected = [] if stores.strip().casefold() in ("", "todas", "todas as lojas") else [stores]
    else:
        selected = list(stores or [])
    if not selected:
        return
    placeholders = []
    for index, store in enumerate(selected):
        name = f"loja_{index}"
        placeholders.append(f":{name}")
        binds[name] = _store_bind(store)
    conditions.append("V.COD_LOJA IN (" + ", ".join(placeholders) + ")")


def load_cash(config, start: date, end: date, stores=None) -> pd.DataFrame:
    conditions = [
        "NVL(V.FLG_INATIVO, 'N') = 'N'",
        "((V.FLG_QUITADO = 'S' AND V.DTA_PGTO >= :data_inicio AND V.DTA_PGTO < :data_fim)"
        " OR (V.FLG_QUITADO = 'N' AND V.DTA_BASE_PROJECAO >= :data_inicio AND V.DTA_BASE_PROJECAO < :data_fim))",
    ]
    binds = {"data_inicio": start, "data_fim": end + timedelta(days=1), "limite": 50000}
    _add_store_filter(conditions, binds, stores)
    where = " AND ".join(conditions)
    sql = f"""SELECT * FROM (
        SELECT V.COD_LOJA, V.NUM_REGISTRO, V.TIPO_CONTA, V.TIPO_PARCEIRO,
               V.COD_PARCEIRO, V.COD_CATEGORIA, V.DTA_EMISSAO, V.DTA_VENCIMENTO,
               V.DTA_PGTO, V.DTA_PREVISTA_PGTO, V.FLG_QUITADO, V.FLG_PREVISAO,
               V.VAL_PARCELA, V.DES_NATUREZA_CAIXA, V.VAL_CAIXA_ASSINADO,
               V.DTA_CAIXA_REALIZADO, V.DTA_CAIXA_PREVISTO, V.DTA_BASE_PROJECAO
          FROM VW_M360_FIN_FLUXO_CAIXA V
         WHERE {where}
         ORDER BY COALESCE(V.DTA_CAIXA_REALIZADO, V.DTA_BASE_PROJECAO), V.NUM_REGISTRO
    ) WHERE ROWNUM <= :limite"""
    return query_frame(config, sql, binds)


def load_cash_summary(config, start: date, end: date, stores=None) -> pd.DataFrame:
    """Complete period totals grouped in Oracle, independent of detail row caps."""
    conditions = [
        "NVL(V.FLG_INATIVO, 'N') = 'N'",
        "((V.FLG_QUITADO = 'S' AND V.DTA_PGTO >= :data_inicio AND V.DTA_PGTO < :data_fim)"
        " OR (V.FLG_QUITADO = 'N' AND COALESCE(V.DTA_PREVISTA_PGTO, V.DTA_VENCIMENTO) >= :data_inicio"
        " AND COALESCE(V.DTA_PREVISTA_PGTO, V.DTA_VENCIMENTO) < :data_fim))",
    ]
    binds = {"data_inicio": start, "data_fim": end + timedelta(days=1)}
    _add_store_filter(conditions, binds, stores)
    period = "TRUNC(CASE WHEN V.FLG_QUITADO = 'S' THEN V.DTA_PGTO ELSE COALESCE(V.DTA_PREVISTA_PGTO, V.DTA_VENCIMENTO) END, 'MM')"
    columns = "V.COD_LOJA, V.DES_LOJA, V.TIPO_CONTA, V.TIPO_PARCEIRO, V.COD_PARCEIRO, V.DES_PARCEIRO, V.COD_CATEGORIA, V.DES_CATEGORIA, V.TIPO_CATEGORIA, V.TIPO_FLUXO, V.FLG_QUITADO"
    sql = f"""SELECT {columns}, {period} AS MES_CAIXA,
                      SUM(NVL(V.VAL_PARCELA, 0)) AS VALOR,
                      COUNT(*) AS QUANTIDADE,
                      SUM(CASE WHEN V.FLG_QUITADO = 'S' AND V.DTA_PGTO - V.DTA_VENCIMENTO > 30
                               THEN NVL(V.VAL_PARCELA, 0) ELSE 0 END) AS VALOR_ATRASO_30D,
                      SUM(CASE WHEN V.FLG_QUITADO = 'S' AND V.DTA_PGTO - V.DTA_VENCIMENTO > 30
                               THEN 1 ELSE 0 END) AS QTD_ATRASO_30D
                 FROM VW_M360_FIN_FLUXO_BASE V
                WHERE {' AND '.join(conditions)}
                GROUP BY {columns}, {period}
                ORDER BY MES_CAIXA, V.COD_LOJA, V.TIPO_CONTA, V.COD_CATEGORIA"""
    return query_frame(config, sql, binds)


def load_payables_receivables(config, start: date, end: date, stores=None) -> pd.DataFrame:
    """Due-date totals grouped by month, type and settlement status."""
    conditions = [
        "NVL(V.FLG_INATIVO, 'N') = 'N'",
        "V.DTA_VENCIMENTO >= :data_inicio AND V.DTA_VENCIMENTO < :data_fim",
    ]
    binds = {"data_inicio": start, "data_fim": end + timedelta(days=1)}
    _add_store_filter(conditions, binds, stores)
    sql = f"""SELECT TRUNC(V.DTA_VENCIMENTO, 'MM') AS MES_VENCIMENTO,
                      V.TIPO_CONTA, V.FLG_QUITADO,
                      CASE WHEN V.FLG_QUITADO = 'N' AND V.DTA_VENCIMENTO < TRUNC(SYSDATE)
                           THEN 'S' ELSE 'N' END AS FLG_VENCIDO,
                      SUM(NVL(V.VAL_PARCELA, 0)) AS VALOR, COUNT(*) AS QUANTIDADE
                 FROM VW_M360_FIN_FLUXO_BASE V
                WHERE {' AND '.join(conditions)}
                GROUP BY TRUNC(V.DTA_VENCIMENTO, 'MM'), V.TIPO_CONTA, V.FLG_QUITADO,
                         CASE WHEN V.FLG_QUITADO = 'N' AND V.DTA_VENCIMENTO < TRUNC(SYSDATE)
                              THEN 'S' ELSE 'N' END
                ORDER BY MES_VENCIMENTO, V.TIPO_CONTA, V.FLG_QUITADO"""
    return query_frame(config, sql, binds)


def load_overdue_by_partner(config, stores=None) -> pd.DataFrame:
    conditions = [
        "NVL(V.FLG_INATIVO, 'N') = 'N'", "V.FLG_QUITADO = 'N'",
        "V.DTA_VENCIMENTO < TRUNC(SYSDATE)",
    ]
    binds = {}
    _add_store_filter(conditions, binds, stores)
    sql = f"""SELECT V.TIPO_CONTA, V.TIPO_PARCEIRO, V.COD_PARCEIRO, V.DES_PARCEIRO,
                      SUM(NVL(V.VAL_PARCELA, 0)) AS VALOR_VENCIDO, COUNT(*) AS QUANTIDADE
                 FROM VW_M360_FIN_FLUXO_BASE V
                WHERE {' AND '.join(conditions)}
                GROUP BY V.TIPO_CONTA, V.TIPO_PARCEIRO, V.COD_PARCEIRO, V.DES_PARCEIRO
                ORDER BY VALOR_VENCIDO DESC"""
    return query_frame(config, sql, binds)


def load_next_30_days(config, stores=None) -> pd.DataFrame:
    conditions = [
        "NVL(V.FLG_INATIVO, 'N') = 'N'", "V.FLG_QUITADO = 'N'",
        "COALESCE(V.DTA_PREVISTA_PGTO, V.DTA_VENCIMENTO) >= TRUNC(SYSDATE)",
        "COALESCE(V.DTA_PREVISTA_PGTO, V.DTA_VENCIMENTO) < TRUNC(SYSDATE) + 31",
    ]
    binds = {}
    _add_store_filter(conditions, binds, stores)
    sql = f"""SELECT V.TIPO_CONTA, SUM(NVL(V.VAL_PARCELA, 0)) AS VALOR,
                      COUNT(*) AS QUANTIDADE
                 FROM VW_M360_FIN_FLUXO_BASE V
                WHERE {' AND '.join(conditions)}
                GROUP BY V.TIPO_CONTA"""
    return query_frame(config, sql, binds)


def load_inconsistencies(config, start: date, end: date, stores=None) -> pd.DataFrame:
    conditions = ["V.DTA_PGTO >= :data_inicio", "V.DTA_PGTO < :data_fim"]
    binds = {"data_inicio": start, "data_fim": end + timedelta(days=1), "limite": 10000}
    _add_store_filter(conditions, binds, stores)
    where = " AND ".join(conditions)
    sql = f"""SELECT * FROM (
        SELECT V.NUM_REGISTRO, V.COD_LOJA, V.DES_LOJA, V.NUM_DOCTO,
               V.TIPO_CONTA, V.COD_CATEGORIA, V.DES_CATEGORIA, V.DTA_PGTO,
               V.DTA_QUITADA, V.DIF_DIAS, V.DES_INCONSISTENCIA, V.VALOR_TITULO
          FROM VW_M360_FIN_INCONSISTENCIAS V
         WHERE {where}
         ORDER BY V.DTA_PGTO DESC, V.NUM_REGISTRO
    ) WHERE ROWNUM <= :limite"""
    return query_frame(config, sql, binds)
