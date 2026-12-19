import numpy as np
from sklearn.linear_model import SGDClassifier

class EcommerceFLClient:
    """Локальный клиент FL (аналог flwr.client.NumPyClient): данные не покидают узел."""
    def __init__(self, client_id: str, X_local: np.ndarray, y_local: np.ndarray):
        self.client_id = client_id
        self.X = X_local
        self.y = y_local
        self.model = SGDClassifier(loss="log_loss", alpha=1e-3, max_iter=1, warm_start=True, random_state=42)
        # Инициализация размерности весов на локальных классах
        self.model.partial_fit(self.X[:2], self.y[:2], classes=np.array([0, 1]))

    def get_parameters(self) -> tuple[np.ndarray, np.ndarray]:
        return self.model.coef_.copy(), self.model.intercept_.copy()

    def fit(self, global_coef: np.ndarray, global_intercept: np.ndarray, local_epochs: int = 5) -> tuple[np.ndarray, np.ndarray, int]:
        self.model.coef_ = global_coef.copy()
        self.model.intercept_ = global_intercept.copy()
        rng = np.random.default_rng(42)
        for _ in range(local_epochs):
            perm = rng.permutation(len(self.X))
            self.model.partial_fit(self.X[perm], self.y[perm])
        # Наружу возвращаются ТОЛЬКО параметры модели и число локальных примеров (сырые данные остаются на клиенте!)
        return self.model.coef_.copy(), self.model.intercept_.copy(), len(self.X)
