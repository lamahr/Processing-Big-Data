import numpy as np
import pandas as pd

def evaluate_k_anonymity(df: pd.DataFrame, qi_cols: list) -> dict:
    """Расчёт k_min, числа редких комбинаций (count <= 2) и записей-одиночек (count == 1)."""
    counts = df.groupby(qi_cols, dropna=False).size()
    return {
        "k_min": int(counts.min()),
        "combos_le_2": int((counts <= 2).sum()),
        "singletons": int((counts == 1).sum()),
        "n_combos": int(len(counts)),
        "min_group_share_pct": round(float((counts <= 2).sum() / len(counts) * 100.0), 2),
    }

def generalize_customers(df: pd.DataFrame, level: str) -> pd.DataFrame:
    """Иерархическое обобщение квазиидентификаторов для достижения целевого k."""
    out = df.copy()
    fed_district_map = {
        "Кемеровская область": "Сибирский ФО",
        "Новосибирская область": "Сибирский ФО",
        "Томская область": "Сибирский ФО",
        "Алтайский край": "Сибирский ФО",
        "Москва": "Центральный ФО",
        "Санкт-Петербург": "Северо-Западный ФО",
    }
    macro_region_map = {
        "Сибирский ФО": "Азиатская часть РФ",
        "Центральный ФО": "Европейская часть РФ",
        "Северо-Западный ФО": "Европейская часть РФ",
    }

    if level == "raw":
        return out
    elif level == "k2":
        # Уровень 1 (цель k >= 2): год рождения в 5-летние интервалы, год регистрации в 2-летние интервалы
        out["birth_year"] = (out["birth_year"] // 5 * 5).astype(str) + "-" + (out["birth_year"] // 5 * 5 + 4).astype(str)
        out["reg_year"] = (out["reg_year"] // 2 * 2).astype(str) + "-" + (out["reg_year"] // 2 * 2 + 1).astype(str)
    elif level == "k5":
        # Уровень 2 (цель k >= 5): 10-летние возрастные бины + федеральные округа + 4-летние окна регистрации
        out["birth_year"] = (out["birth_year"] // 10 * 10).astype(str) + "-" + (out["birth_year"] // 10 * 10 + 9).astype(str)
        out["region"] = out["region"].map(fed_district_map)
        out["reg_year"] = np.where(out["reg_year"] <= 2022, "2019-2022", "2023-2025")
    elif level == "k10":
        # Уровень 3 (цель k >= 10): 20-летние поколения + макрорегион + укрупнение сегмента + единый период регистрации
        out["birth_year"] = np.where(out["birth_year"] < 1985, "1965-1984", "1985-2004")
        out["region"] = out["region"].map(fed_district_map).map(macro_region_map)
        out["segment"] = np.where(out["segment"].isin(["gold", "vip"]), "premium", "mass")
        out["reg_year"] = "2019-2025"
    return out
