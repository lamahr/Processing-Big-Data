import os
import hashlib
from datetime import datetime
import pandas as pd

REQUIRED_COLUMNS = ["event_time", "event_type", "product_id", "category_id", "category_code", "brand", "price", "user_id", "user_session"]

def check_schema_drift(df: pd.DataFrame) -> tuple[bool, str]:
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        return False, f"CRITICAL SCHEMA DRIFT: отсутствуют обязательные колонки {missing_cols}!"
    return True, "OK"

def add_idempotency_metadata(df: pd.DataFrame, batch_id: str) -> pd.DataFrame:
    df = df.copy()
    key_cols = ["event_time", "user_session", "product_id", "event_type", "price"]
    df = df.drop_duplicates(subset=key_cols).copy()
    raw_key_str = (
        df["event_time"].astype(str) + "|" +
        df["user_session"].fillna("no_session").astype(str) + "|" +
        df["product_id"].astype(str) + "|" +
        df["event_type"].astype(str) + "|" +
        df["price"].round(2).astype(str)
    )
    df["idempotency_key"] = [hashlib.md5(s.encode("utf-8")).hexdigest() for s in raw_key_str]
    df["batch_id"] = batch_id
    df["load_timestamp"] = datetime.now()
    return df

def split_valid_and_dlq(df_raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = df_raw.copy()
    reasons = pd.Series("", index=df.index)
    reasons[df["price"].isna() | (df["price"] <= 0)] += "invalid_price_le_zero; "
    reasons[df["price"] > 50_000] += "price_outlier_gt_50k; "
    reasons[~df["event_type"].isin(["view", "cart", "purchase"])] += "unknown_event_type; "
    reasons[df["product_id"].isna() | (df["product_id"] <= 0)] += "missing_product_id; "

    is_bad = reasons != ""
    df_bad = df[is_bad].copy()
    df_bad["error_reason"] = reasons[is_bad].str.strip()
    return df[~is_bad].copy(), df_bad
