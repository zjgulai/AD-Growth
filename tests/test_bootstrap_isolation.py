import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi.testclient import TestClient

import app as app_module
import ad_growth.classifier as classifier_module
from ad_growth.classifier import HighThroughputAdClassifier
from ad_growth.credential_vault import resolve_live_llm_key, save_provider_credential
from ad_growth.ingestors import load_seed_csv
from ad_growth.schema import AdRawRecord
from ad_growth.storage import AdGrowthStore


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch):
    blockers = [
        AsyncMock(side_effect=AssertionError("Unexpected async HTTP request")),
        Mock(side_effect=AssertionError("Unexpected sync HTTP request")),
        Mock(side_effect=AssertionError("Unexpected DNS lookup")),
        Mock(side_effect=AssertionError("Unexpected socket connection")),
    ]
    monkeypatch.setattr(httpx.AsyncClient, "send", blockers[0])
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blockers[1])
    monkeypatch.setattr("socket.getaddrinfo", blockers[2])
    monkeypatch.setattr("socket.socket.connect", blockers[3])
    monkeypatch.setattr("socket.socket.connect_ex", blockers[3])
    yield
    for blocker in blockers:
        blocker.assert_not_called()


@pytest.fixture
def isolated_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AdGrowthStore:
    store = AdGrowthStore(db_path=str(tmp_path / "bootstrap.duckdb"))
    monkeypatch.setenv("DUCKDB_PATH", store.root_db_path)
    monkeypatch.setattr(app_module.settings, "duckdb_path", store.root_db_path)
    monkeypatch.setattr(app_module, "store", store)
    monkeypatch.setattr(app_module, "classifier", HighThroughputAdClassifier())
    monkeypatch.setattr(app_module.settings, "enable_multimodal_enrich", True)
    monkeypatch.setattr(app_module.settings, "auto_notify_on_batch", True)
    return store


@pytest.mark.parametrize("key_source", ["none", "env", "settings", "vault"])
def test_empty_bootstrap_is_local_sample_even_with_keys(
    isolated_store: AdGrowthStore, monkeypatch: pytest.MonkeyPatch, key_source: str
) -> None:
    key = "fixture-only-bootstrap-proxy-key"
    if key_source == "env":
        monkeypatch.setenv("PROXY_API_KEY", key)
    elif key_source == "settings":
        monkeypatch.setattr(app_module.settings, "proxy_api_key", key)
    elif key_source == "vault":
        save_provider_credential(isolated_store, "PROXY_API_KEY", key)
    expected_key = key if key_source != "none" else ""
    assert resolve_live_llm_key(isolated_store) == expected_key

    enrich = AsyncMock(side_effect=AssertionError("Bootstrap must skip enrichment"))
    notify = AsyncMock(side_effect=AssertionError("Bootstrap must not push alerts"))
    provider = Mock(side_effect=AssertionError("Bootstrap must skip LLM clients"))
    monkeypatch.setattr(app_module.enricher, "enrich_batch", enrich)
    monkeypatch.setattr(app_module.notifier, "push_alert", notify)
    monkeypatch.setattr(classifier_module, "AsyncOpenAI", provider)

    with TestClient(app_module.app) as client:
        assert client.get("/healthz").status_code == 200
        telemetry = client.get("/api/telemetry").json()

    ads = isolated_store.list_ads()
    assert len(ads) == 25
    assert {ad["ad_id"] for ad in ads} == {rec.ad_id for rec in load_seed_csv()}
    assert {ad["engine_mode"] for ad in ads} == {"seed_sample:local_rules"}
    assert all(ad["cost_usd"] == 0 for ad in ads)
    assert telemetry["engine_mode"] == "seed_sample:local_rules"
    assert telemetry["total_cost_usd"] == 0
    assert telemetry["typed_judgements"] == 25 * 16
    assert next(ad for ad in ads if ad["ad_id"] == "MC-002")["message_match"] == "BREAKS_INSURANCE_PATH"
    assert resolve_live_llm_key(isolated_store) == expected_key
    assert app_module.settings.auto_notify_on_batch is True
    assert app_module.settings.enable_multimodal_enrich is True
    enrich.assert_not_called()
    notify.assert_not_called()
    provider.assert_not_called()


def test_existing_ads_and_telemetry_survive_repeated_startup(
    isolated_store: AdGrowthStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows, telemetry = asyncio.run(app_module.classifier.classify_batch([
        AdRawRecord(ad_id="EXISTING-1", brand="Existing", headline="Existing uploaded creative")
    ]))
    isolated_store.save_batch(rows, telemetry)
    before_ads = isolated_store.list_ads()
    before_telemetry = isolated_store.get_telemetry()
    monkeypatch.setenv("PROXY_API_KEY", "fixture-only-restart-key")
    seed = Mock(side_effect=AssertionError("Existing ads must not be reseeded"))
    save = Mock(side_effect=AssertionError("Startup must not rewrite existing ads"))
    monkeypatch.setattr(app_module, "load_seed_csv", seed)
    monkeypatch.setattr(isolated_store, "save_batch", save)
    for _ in range(2):
        with TestClient(app_module.app):
            pass
    assert isolated_store.list_ads() == before_ads
    assert isolated_store.get_telemetry() == before_telemetry
    seed.assert_not_called()
    save.assert_not_called()


@pytest.mark.parametrize("empty", [False, True])
def test_local_only_classification_never_resolves_keys(
    monkeypatch: pytest.MonkeyPatch, empty: bool
) -> None:
    key_lookup = Mock(side_effect=AssertionError("Local rules must not resolve credentials"))
    monkeypatch.setattr(classifier_module, "resolve_live_llm_key", key_lookup)
    records = [] if empty else [load_seed_csv()[0], load_seed_csv()[0]]
    rows, telemetry = asyncio.run(HighThroughputAdClassifier().classify_batch(records, local_only=True))
    assert len(rows) == (0 if empty else 1)
    assert telemetry.dedup_saved_ads == (0 if empty else 1)
    assert telemetry.engine_mode == "smart_deterministic_engine"
    assert telemetry.total_cost_usd == 0
    assert all(row.cost_usd == 0 and row.engine_mode == "smart_deterministic_engine" for row in rows)
    key_lookup.assert_not_called()


@pytest.mark.parametrize("entry", ["/api/run-seed", "/api/upload-csv", "/api/run-entry-b"])
def test_explicit_actions_keep_provider_enrichment_and_notifications(
    isolated_store: AdGrowthStore, monkeypatch: pytest.MonkeyPatch, entry: str
) -> None:
    monkeypatch.setenv("PROXY_API_KEY", "fixture-only-explicit-provider-key")
    record = AdRawRecord(ad_id="EXPLICIT-1", brand="Fixture", headline="Quiet pump")
    enriched = record.model_copy(update={"visual_notes": "Fixture enriched visual digest"})
    judgement = classifier_module._deterministic_maternal_fallback(enriched).model_copy(
        update={"action_recommendation": "Fixture provider judgement"}
    )
    completion = AsyncMock(return_value=SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=judgement.model_dump_json()))],
        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=100),
    ))
    provider = Mock(return_value=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=completion))))
    enrich = AsyncMock(return_value=[enriched])
    notify = AsyncMock(return_value={"status": "fixture-notified"})
    fetch = AsyncMock(return_value=[record])
    monkeypatch.setattr(classifier_module, "AsyncOpenAI", provider)
    monkeypatch.setattr(app_module.enricher, "enrich_batch", enrich)
    monkeypatch.setattr(app_module.notifier, "push_alert", notify)
    monkeypatch.setattr(app_module, "fetch_apify_brand_ads", fetch)

    with TestClient(app_module.app) as client:
        assert isolated_store.get_telemetry()["engine_mode"] == "seed_sample:local_rules"
        provider.assert_not_called()
        enrich.assert_not_called()
        notify.assert_not_called()
        monkeypatch.setattr(app_module, "load_seed_csv", lambda: [record])
        if entry == "/api/upload-csv":
            response = client.post(entry, files={"file": ("fixture.csv", "ad_id,brand,headline\nEXPLICIT-1,Fixture,Quiet pump\n", "text/csv")})
        elif entry == "/api/run-entry-b":
            response = client.post(entry, json={"brands": ["Fixture"], "limit_per_brand": 1})
        else:
            response = client.post(entry)

    assert response.status_code == 200
    assert response.json()["telemetry"]["engine_mode"] == f"live_proxy:{app_module.settings.classifier_model}"
    assert response.json()["telemetry"]["total_cost_usd"] > 0
    assert isolated_store.list_ads()[0]["action_recommendation"] == "Fixture provider judgement"
    enrich.assert_awaited_once()
    assert enrich.await_args.args[0][0].ad_id == record.ad_id
    completion.assert_awaited_once()
    assert enriched.visual_notes in completion.await_args.kwargs["messages"][1]["content"]
    notify.assert_awaited_once_with(dry_run=False)
    assert provider.call_args.kwargs["api_key"] == "fixture-only-explicit-provider-key"
    assert fetch.await_count == (1 if entry == "/api/run-entry-b" else 0)
