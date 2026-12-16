import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

def run_batch_training(train_df: pd.DataFrame, feature_cols: list, target_col: str = "demand_qty"):
    pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
        ("regressor", RandomForestRegressor(n_estimators=150, max_depth=10, random_state=42, n_jobs=1)),
    ])
    pipe.fit(train_df[feature_cols], np.log1p(train_df[target_col]))
    return pipe
