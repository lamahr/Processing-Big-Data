from pathlib import Path
import yaml
import requests

BASE_DIR = Path(__file__).resolve().parent.parent

def test_storage_tiering_cost_optimization():
    """Вариант №5: Проверка снижения затрат на хранение >= 50% через Data Tiering."""
    resp = requests.get("http://localhost:8000/tiering-report", timeout=3)
    assert resp.status_code == 200
    data = resp.json()
    savings = float(data["savings_pct"])
    print(f"\n[COST TIERING TEST] Baseline=${data['baseline_monthly_usd']}/mo -> Tiered=${data['optimized_monthly_usd']}/mo | Savings={savings:.2f}% (Target >= 50%)")
    assert savings >= 50.0, f"Экономия на хранении {savings:.2f}% < 50%"

def test_gpu_manifest_and_plugins_validation():
    """Локальная валидация GPU-манифеста (аналог kubectl --dry-run=client) и проверка spark.plugins."""
    gpu_yaml_path = BASE_DIR / "kubernetes" / "manifests" / "gpu-job.yaml"
    assert gpu_yaml_path.exists(), "gpu-job.yaml not found!"
    manifest = yaml.safe_load(gpu_yaml_path.read_text(encoding="utf-8"))

    assert manifest["kind"] == "Job"
    pod_spec = manifest["spec"]["template"]["spec"]
    assert pod_spec["nodeSelector"].get("accelerator") == "nvidia-gpu"
    assert any(t["key"] == "https://nvidia.com" for t in pod_spec["tolerations"])

    container = pod_spec["containers"][0]
    args_str = " ".join(container["args"])
    assert "spark.plugins=com.nvidia.spark.SQLPlugin" in args_str, "Missing RAPIDS SQLPlugin!"
    assert "spark.task.resource.gpu.amount=0.25" in args_str, "Missing spark.task.resource.gpu.amount!"
    assert container["resources"]["limits"]["https://nvidia.com"] == 1
    print("\n[GPU MANIFEST VALIDATION] Dry-run YAML schema & spark.plugins=com.nvidia.spark.SQLPlugin: PASSED")
