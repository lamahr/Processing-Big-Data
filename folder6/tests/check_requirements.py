from pathlib import Path
import yaml

BASE_DIR = Path(__file__).resolve().parent.parent

def test_kubernetes_manifests_syntax():
    """Проверка валидности всех Kubernetes-манифестов (Spark, Flink, KEDA, Tiering)."""
    yaml_files = list((BASE_DIR / "kubernetes").rglob("*.yaml"))
    assert len(yaml_files) >= 6, f"Ожидалось >= 6 манифестов, найдено {len(yaml_files)}"
    for yf in yaml_files:
        docs = list(yaml.safe_load_all(yf.read_text(encoding="utf-8")))
        for doc in docs:
            assert "apiVersion" in doc and "kind" in doc, f"Invalid K8s manifest: {yf}"
    print(f"\n[K8S VALIDATION] Проверено {len(yaml_files)} YAML-манифестов: все валидны!")
