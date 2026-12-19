import numpy as np
import pandas as pd
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score

def compute_dcr_nndr(real_df: pd.DataFrame, synth_df: pd.DataFrame, num_cols: list, cat_cols: list) -> dict:
    """Расчёт Distance to Closest Record (DCR) и Nearest Neighbor Distance Ratio (NNDR)."""
    prep = ColumnTransformer([
        ("num", StandardScaler(), num_cols),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols),
    ])
    X_r = prep.fit_transform(real_df[num_cols + cat_cols])
    X_s = prep.transform(synth_df[num_cols + cat_cols])

    nn = NearestNeighbors(n_neighbors=2, metric="euclidean").fit(X_r)
    dists, _ = nn.kneighbors(X_s)
    d1 = dists[:, 0]
    d2 = np.maximum(dists[:, 1], 1e-8)
    nndr = d1 / d2
    return {
        "dcr_median": round(float(np.median(d1)), 4),
        "dcr_p05": round(float(np.percentile(d1, 5)), 4),
        "exact_matches_dcr_zero": int((d1 < 1e-6).sum()),
        "nndr_median": round(float(np.median(nndr)), 4),
    }

def evaluate_anonymeter_attacks(real_train: pd.DataFrame, synth_df: pd.DataFrame, control_df: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """
    Реализация трёх атак EDPB / Anonymeter (singling-out, linkability, inference)
    со сравнением риска атаки против контрольной базовой линии (95% ДИ).
    """
    rng = np.random.default_rng(seed)
    n_attacks = min(500, len(control_df))

    def wilson_ci(successes: int, n: int):
        p = successes / max(n, 1)
        margin = 1.96 * np.sqrt(max(p * (1.0 - p), 1e-6) / max(n, 1))
        return round(max(0.0, p - margin), 4), round(min(1.0, p + margin), 4)

    # Атака 1: Singling-out (выделение уникальной комбинации QI в синтетике)
    qi = ["birth_year", "region", "segment", "reg_year"]
    synth_counts = synth_df.groupby(qi).size()
    unique_synth_keys = set(synth_counts[synth_counts == 1].index.tolist())

    so_real_hits = sum(1 for row in real_train[qi].sample(n_attacks, random_state=seed).itertuples(index=False) if tuple(row) in unique_synth_keys)
    so_ctrl_hits = sum(1 for row in control_df[qi].sample(n_attacks, random_state=seed).itertuples(index=False) if tuple(row) in unique_synth_keys)

    # Атака 2: Linkability (связывание двух половин признаков через ближайшего соседа в синтетике)
    half_a = ["region", "segment", "birth_year"]
    half_b = ["category", "discount_pct", "is_returned"]
    s_lookup = set(synth_df[half_a + half_b].itertuples(index=False, name=None))

    link_real_hits = sum(1 for row in real_train[half_a + half_b].sample(n_attacks, random_state=seed).itertuples(index=False, name=None) if row in s_lookup)
    link_ctrl_hits = sum(1 for row in control_df[half_a + half_b].sample(n_attacks, random_state=seed).itertuples(index=False, name=None) if row in s_lookup)

    # Атака 3: Inference (вывод чувствительного атрибута is_returned по остальным признакам, обученным на синтетике)
    feat_cols = ["birth_year", "region", "segment", "reg_year", "category", "price", "quantity", "discount_pct", "delivery_days"]
    prep = ColumnTransformer([
        ("num", StandardScaler(), ["price", "quantity", "discount_pct", "delivery_days"]),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["birth_year", "region", "segment", "reg_year", "category"]),
    ])
    Xs = prep.fit_transform(synth_df[feat_cols])
    ys = synth_df["is_returned"].astype(int).values
    att_clf = RandomForestClassifier(n_estimators=80, max_depth=6, random_state=seed, n_jobs=1).fit(Xs, ys)

    Xr_sub = prep.transform(real_train[feat_cols].sample(n_attacks, random_state=seed))
    yr_sub = real_train["is_returned"].sample(n_attacks, random_state=seed).astype(int).values
    Xc_sub = prep.transform(control_df[feat_cols].sample(n_attacks, random_state=seed))
    yc_sub = control_df["is_returned"].sample(n_attacks, random_state=seed).astype(int).values

    inf_real_hits = int((att_clf.predict(Xr_sub) == yr_sub).sum())
    inf_ctrl_hits = int((att_clf.predict(Xc_sub) == yc_sub).sum())

    rows = []
    for name, r_h, c_h in [
        ("1. Singling-out (выделение субъекта)", so_real_hits, so_ctrl_hits),
        ("2. Linkability (связывание записей)", link_real_hits, link_ctrl_hits),
        ("3. Inference (вывод атрибута возврата)", inf_real_hits, inf_ctrl_hits),
    ]:
        r_rate = r_h / n_attacks
        c_rate = c_h / n_attacks
        _, c_hi = wilson_ci(c_h, n_attacks)
        # Эффективный риск атаки с поправкой на контрольную линию (формула Anonymeter)
        priv_risk = max(0.0, (r_rate - c_rate) / max(1.0 - c_rate, 1e-6))
        rows.append({
            "Атака (Anonymeter / EDPB)": name,
            "Успех на Train (%)": round(r_rate * 100, 2),
            "Контрольная линия Holdout (%)": round(c_rate * 100, 2),
            "Верхняя граница 95% ДИ контроля (%)": round(c_hi * 100, 2),
            "Риск утечки (Privacy Risk)": round(priv_risk, 4),
            "Статус гейта": "PASSED" if r_rate <= c_hi + 0.01 else "WARNING",
        })
    return pd.DataFrame(rows)

def evaluate_membership_inference(real_train: pd.DataFrame, synth_df: pd.DataFrame, control_df: pd.DataFrame, num_cols: list, cat_cols: list, seed: int = 42) -> dict:
    """Бонус: Membership Inference Attack (расстояние + shadow discriminator на синтетике)."""
    prep = ColumnTransformer([
        ("num", StandardScaler(), num_cols),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols),
    ])
    X_s = prep.fit_transform(synth_df[num_cols + cat_cols])
    nn = NearestNeighbors(n_neighbors=1, metric="euclidean").fit(X_s)

    n_eval = min(len(control_df), 1500)
    X_mem = prep.transform(real_train[num_cols + cat_cols].sample(n_eval, random_state=seed))
    X_non = prep.transform(control_df[num_cols + cat_cols].sample(n_eval, random_state=seed))

    # Атакующий предполагает, что запись из train, если она ближе к синтетическим точкам
    d_mem, _ = nn.kneighbors(X_mem)
    d_non, _ = nn.kneighbors(X_non)
    scores = np.concatenate([-d_mem.ravel(), -d_non.ravel()])
    labels = np.concatenate([np.ones(n_eval), np.zeros(n_eval)])
    mia_auc = float(roc_auc_score(labels, scores))
    advantage = max(0.0, 2.0 * (mia_auc - 0.5))
    return {
        "mia_roc_auc": round(mia_auc, 4),
        "membership_advantage": round(advantage, 4),
    }
