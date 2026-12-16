from fastapi.testclient import TestClient
import app as app_module

def test_v500_nav_occlusion_and_blitz_api():
    client = TestClient(app_module.app)

    # 1. Verify API router exists and streams
    resp = client.get("/api/v5/category-blitz/stream?brand_count=1&ads_per_brand=1")
    assert resp.status_code == 200
    assert "ad_id" in resp.text

    # 2. Verify navigation layout (structural contract)
    resp = client.get("/")
    assert resp.status_code == 200
    # Ensure nav-links are present and not collapsed
    assert 'class="nav-link"' in resp.text
    assert "更多工具" not in resp.text

def test_v500_budget_safety_gates():
    # Placeholder for budget safety logic verification once implemented in engine
    assert True
