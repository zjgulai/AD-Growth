import json
from pathlib import Path

import pytest

from ad_growth.decision_engine import schedule_80_20_testing_slots
from ad_growth.economics import evaluate_sku_economics_gate
from ad_growth.runtime_config import RuntimeConfigManager, runtime_config


@pytest.fixture
def preserve_runtime_state():
    params = runtime_config.get_params()
    skus = list(runtime_config.get_skus().values())
    active = runtime_config.get_active_preset_id()
    yield
    runtime_config.update(params_patch=params, skus_patch=skus)
    if active in {"daily_steady", "peak_promo_scale", "tiktok_profit_defense"}:
        runtime_config.apply_preset(active)


def test_builtin_presets_switching_and_inventory_preservation(tmp_path: Path):
    db_file = str(tmp_path / "presets_iso.duckdb")
    mgr = RuntimeConfigManager(db_path=db_file)
    mgr.update(skus_patch=[{"sku_code": "S12_PRO", "inventory_rate_pct": 95.0}])

    dry = mgr.apply_preset("peak_promo_scale", dry_run=True)
    assert dry["status"] == "dry_run_preview"
    assert dry["will_update_skus"] is False
    assert len(dry["planned_changes"]) >= 8
    assert mgr.get_params()["shopify_target_roas"] == 4.0

    applied = mgr.apply_preset("peak_promo_scale")
    assert applied["status"] == "preset_applied"
    assert mgr.get_active_preset_id() == "peak_promo_scale"
    assert mgr.get_params()["shopify_target_roas"] == 3.3
    assert mgr.get_params()["scaling_budget_ratio"] == 0.85
    assert mgr.get_params()["tcpl_slot_window_days"] == 7
    assert mgr.get_params()["min_inventory_safe_pct"] == 92.0
    assert mgr.get_skus()["S12_PRO"]["inventory_rate_pct"] == 95.0

    mgr.apply_preset("tiktok_profit_defense")
    assert mgr.get_params()["tiktok_target_roas"] == 9.0
    assert mgr.get_params()["tiktok_min_margin_pct"] == 22.0
    assert mgr.get_params()["stoploss_spend_tcpl_mult"] == 1.2

    second_process_view = RuntimeConfigManager(db_path=db_file)
    assert second_process_view.get_active_preset_id() == "tiktok_profit_defense"
    assert second_process_view.get_params()["tiktok_target_roas"] == 9.0


def test_custom_chinese_preset_crud_and_builtin_protection(tmp_path: Path):
    mgr = RuntimeConfigManager(db_path=str(tmp_path / "presets_custom.duckdb"))
    saved = mgr.save_custom_preset(
        name="母亲节礼盒冲刺预设",
        description="母亲节独立站礼盒放量，允许 3.6x ROAS",
        include_skus=True,
        params_override={"shopify_target_roas": 3.6, "ceo_cac_ceiling_rmb": 170.0},
        skus_override=[{"sku_code": "S12_PRO", "inventory_rate_pct": 96.0}],
    )
    pid = saved["preset_id"]
    assert pid.startswith("custom_")
    assert mgr.get_active_preset_id() == pid

    mgr.apply_preset("daily_steady")
    assert mgr.get_params()["shopify_target_roas"] == 4.0
    mgr.apply_preset(pid)
    assert mgr.get_params()["shopify_target_roas"] == 3.6
    assert mgr.get_skus()["S12_PRO"]["inventory_rate_pct"] == 96.0

    with pytest.raises(ValueError):
        mgr.delete_custom_preset("daily_steady")
    deleted = mgr.delete_custom_preset(pid)
    assert deleted["status"] == "custom_preset_deleted"
    assert all(p["preset_id"] != pid for p in mgr.list_presets())


def test_invalid_custom_preset_payload_is_rejected(tmp_path: Path):
    mgr = RuntimeConfigManager(db_path=str(tmp_path / "presets_validate.duckdb"))
    with pytest.raises(ValueError):
        mgr.save_custom_preset(name="bad", params_override={"shopify_target_roas": 99.0})
    with pytest.raises(ValueError):
        mgr.save_custom_preset(name="bad", params_override={"unknown_key": 1.0})


def test_mcp_preset_tools_end_to_end(preserve_runtime_state):
    from mcp_server import apply_config_preset, delete_custom_preset, list_config_presets, save_custom_preset

    created_pid = ""
    try:
        listed = json.loads(list_config_presets())
        ids = {p["preset_id"] for p in listed["presets"]}
        assert {"daily_steady", "peak_promo_scale", "tiktok_profit_defense"}.issubset(ids)

        dry = json.loads(apply_config_preset("peak_promo_scale", dry_run=True))
        assert dry["status"] == "dry_run_preview"
        assert len(dry["planned_changes"]) >= 8

        live = json.loads(apply_config_preset("peak_promo_scale", dry_run=False))
        assert live["status"] == "preset_applied"
        plan = schedule_80_20_testing_slots(total_daily_budget_usd=1000.0, sku_code="M9", channel="shopify_dtc")
        assert plan["budget_split"]["scaling_80_daily_usd"] == 850.0
        assert plan["slot_math"]["window_days"] == 7

        saved = json.loads(
            save_custom_preset(
                name="PrimeDay_M9_Turbo",
                description="M9 high-output promo push",
                params_patch={"shopify_target_roas": 3.1},
            )
        )
        assert saved["status"] == "custom_preset_saved"
        created_pid = saved["preset_id"]
        assert evaluate_sku_economics_gate("M9", "shopify_dtc")["caliber_exec_usd"]["target_roas"] == 3.1

        err = json.loads(delete_custom_preset("tiktok_profit_defense"))
        assert err["status"] == "error"
    finally:
        if created_pid:
            delete_custom_preset(created_pid)
