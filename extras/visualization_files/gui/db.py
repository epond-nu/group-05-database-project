"""Database access for the BookstoreDB GUI.

Every statement is parameterized. Multi-step writes run as one T-SQL batch
with SET XACT_ABORT ON inside a transaction, or through the stored
procedures from psm_script.sql / encryption_script.sql, so a failure never
leaves half-written data.

Connection settings (environment variables, all optional):
    BOOKSTORE_SQL_SERVER    default "localhost"
    BOOKSTORE_SQL_DATABASE  default "BookstoreDB"
    BOOKSTORE_SQL_USER / BOOKSTORE_SQL_PASSWORD   SQL login; omit for Windows login
"""
from __future__ import annotations

import os
import re
from decimal import Decimal
from typing import Any, Sequence

import pandas as pd
import pyodbc


class DbError(Exception):
    """A database error with a message that can be shown to the user."""


def _connection_string() -> str:
    server = os.environ.get("BOOKSTORE_SQL_SERVER", "localhost")
    database = os.environ.get("BOOKSTORE_SQL_DATABASE", "BookstoreDB")
    user = os.environ.get("BOOKSTORE_SQL_USER")
    drivers = pyodbc.drivers()
    driver = next((d for d in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server")
                   if d in drivers), None)
    if driver is None:
        raise DbError("No SQL Server ODBC driver is installed. Install 'ODBC Driver 18 for SQL Server'.")
    if user:
        auth = f"UID={user};PWD={os.environ.get('BOOKSTORE_SQL_PASSWORD', '')};"
    else:
        auth = "Trusted_Connection=yes;"
    return f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};{auth}TrustServerCertificate=yes;"


def server_label() -> str:
    return (f"{os.environ.get('BOOKSTORE_SQL_SERVER', 'localhost')} / "
            f"{os.environ.get('BOOKSTORE_SQL_DATABASE', 'BookstoreDB')}")


def friendly(error: pyodbc.Error) -> str:
    """Turn '[Microsoft][ODBC Driver 18 ...][SQL Server]Order is already cancelled. (50012) (SQLExecDirectW)'
    into 'Order is already cancelled.'"""
    raw = str(error.args[1]) if len(error.args) > 1 else str(error)
    messages = re.findall(r"\[SQL Server\]([^\[]+)", raw)
    text = messages[0] if messages else raw
    return re.sub(r"\s*\(\d+\)\s*(\(SQL\w+\))?\s*$", "", text.strip()).strip()


def _connect() -> pyodbc.Connection:
    try:
        return pyodbc.connect(_connection_string(), autocommit=True, timeout=5)
    except pyodbc.Error as e:
        raise DbError(f"Cannot connect to {server_label()}: {friendly(e)}") from e


def _to_frame(cursor: pyodbc.Cursor) -> pd.DataFrame:
    while cursor.description is None:
        if not cursor.nextset():
            return pd.DataFrame()
    columns = [c[0] for c in cursor.description]
    df = pd.DataFrame.from_records([tuple(r) for r in cursor.fetchall()], columns=columns)
    for col in df.columns:
        if df[col].map(lambda v: isinstance(v, Decimal)).any():
            df[col] = df[col].astype(float)
    return df


def query(sql: str, params: Sequence[Any] = ()) -> pd.DataFrame:
    """Run a SELECT and return the rows as a DataFrame."""
    conn = _connect()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, list(params))
        return _to_frame(cursor)
    except pyodbc.Error as e:
        raise DbError(friendly(e)) from e
    finally:
        conn.close()


def run(sql: str, params: Sequence[Any] = ()) -> None:
    """Run a write batch (no result needed). Errors are raised as DbError."""
    conn = _connect()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, list(params))
        while cursor.nextset():  # surface errors raised later in the batch
            pass
    except pyodbc.Error as e:
        raise DbError(friendly(e)) from e
    finally:
        conn.close()


def call(sql: str, params: Sequence[Any] = ()) -> dict[str, Any]:
    """Run a batch that EXECs a stored procedure and ends with SELECT of its OUTPUT parameters.
    Returns that final row as a dict."""
    conn = _connect()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, list(params))
        df = _to_frame(cursor)
        while cursor.nextset():
            pass
        return df.iloc[0].to_dict() if len(df) else {}
    except pyodbc.Error as e:
        raise DbError(friendly(e)) from e
    finally:
        conn.close()


def blank_to_none(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def text(value: Any) -> str:
    """Display value for a text input: '' for NULL/NaN."""
    value = blank_to_none(value)
    return "" if value is None else str(value)


def money(value: float) -> Decimal:
    return Decimal(str(round(float(value), 2)))
