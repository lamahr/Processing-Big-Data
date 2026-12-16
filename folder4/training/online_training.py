import numpy as np
import pandas as pd
from river import compose, linear_model, optim, preprocessing

def build_river_online_model(lr: float = 0.015):
    return compose.Pipeline(
        preprocessing.StandardScaler(),
        linear_model.LinearRegression(optimizer=optim.SGD(lr)),
    )

def stream_online_train_and_predict(stream_df: pd.DataFrame, feature_cols: list, target_col: str = "demand_qty"):
    model = build_river_online_model()
    preds = []
    for _, row in stream_df.iterrows():
        x_dict = {c: float(row[c]) for c in feature_cols}
        y_true = float(np.log1p(row[target_col]))
        y_hat_log = model.predict_one(x_dict)
        preds.append(float(np.maximum(1.0, np.expm1(np.clip(y_hat_log, 0.0, 8.0)))))
        model.learn_one(x_dict, y_true)
    return model, np.array(preds)
