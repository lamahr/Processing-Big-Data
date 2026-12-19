import numpy as np
from sklearn.metrics import roc_auc_score

def run_fedavg_simulation(clients: list, X_test: np.ndarray, y_test: np.ndarray, num_rounds: int = 8) -> dict:
    """Агрегация параметров по алгоритму FedAvg (аналог flwr.server.strategy.FedAvg)."""
    global_coef, global_intercept = clients[0].get_parameters()
    round_history = []

    for rnd in range(1, num_rounds + 1):
        updates = []
        total_samples = 0
        for cl in clients:
            c_coef, c_int, n_k = cl.fit(global_coef, global_intercept, local_epochs=5)
            updates.append((c_coef, c_int, n_k))
            total_samples += n_k

        # Взвешенное усреднение весов FedAvg: w_global = sum((n_k / N) * w_k)
        global_coef = sum((n_k / total_samples) * c_coef for c_coef, _, n_k in updates)
        global_intercept = sum((n_k / total_samples) * c_int for _, c_int, n_k in updates)

        logits = X_test @ global_coef.T + global_intercept
        probs = 1.0 / (1.0 + np.exp(-np.clip(logits.ravel(), -20, 20)))
        auc = float(roc_auc_score(y_test, probs))
        round_history.append({"Раунд FedAvg": rnd, "Клиентов": len(clients), "Примеров": total_samples, "Global ROC-AUC": round(auc, 4)})

    return {"final_auc": round_history[-1]["Global ROC-AUC"], "history": round_history}
