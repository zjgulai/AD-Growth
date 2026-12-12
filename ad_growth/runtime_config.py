"""
Unified Runtime Parameter, Caliber Definition & Formula Registry (Single Source of Truth).
- Persists live overrides in DuckDB (`runtime_config` table) so changes apply immediately across
  economics.py, decision_engine.py, meta_csv_parser.py, classifier.py, and category_streamer.py
  without restarting the server.
- Ships rich metadata (Chinese label, unit, caliber description, math formula, AD-Agent provenance)
  so the Web Configuration Page renders the exact active defaults & full business semantics.
"""
import copy
import datetime as dt
import hashlib
import json
import math
import re
import threading
from pathlib import Path
from typing import Any
import duckdb
from ad_growth.config import settings
from ad_growth.db_lock import DB_WRITE_LOCK
from ad_growth.parameter_schema import PARAMETER_SCHEMA


DEFAULT_SCALAR_VALUES: dict[str, Any] = {item["key"]: item["default"] for item in PARAMETER_SCHEMA}

DEFAULT_SKU_PROFILES: dict[str, dict[str, Any]] = {
    "M9": {
        "sku_code": "M9",
        "display_name": "Momcozy M9 Mobile Flow App Flagship",
        "tactical_role": "flagship_profit",
        "maternal_lifecycle": "postpartum_0_12w",
        "aov_usd": 269.99,
        "base_gross_margin_pct": 56.0,
        "tiktok_net_margin_pct": 24.5,
        "inventory_rate_pct": 94.2,
        "expected_180d_ltv_rmb": 1450.0,
        "amazon_halo_multiplier": 1.30,
        "insurance_eligible": True,
    },
    "M5": {
        "sku_code": "M5",
        "display_name": "Momcozy M5 All-in-One DoubleFit",
        "tactical_role": "volume_defender",
        "maternal_lifecycle": "postpartum_0_12w",
        "aov_usd": 199.99,
        "base_gross_margin_pct": 49.0,
        "tiktok_net_margin_pct": 16.7,
        "inventory_rate_pct": 92.5,
        "expected_180d_ltv_rmb": 1180.0,
        "amazon_halo_multiplier": 1.35,
        "insurance_eligible": True,
    },
    "S12_PRO": {
        "sku_code": "S12_PRO",
        "display_name": "Momcozy S12 Pro Dual-Cup Workhorse",
        "tactical_role": "volume_defender",
        "maternal_lifecycle": "postpartum_0_12w",
        "aov_usd": 139.99,
        "base_gross_margin_pct": 44.0,
        "tiktok_net_margin_pct": 18.2,
        "inventory_rate_pct": 87.5,
        "expected_180d_ltv_rmb": 890.0,
        "amazon_halo_multiplier": 1.25,
        "insurance_eligible": True,
    },
    "AIR_1": {
        "sku_code": "AIR_1",
        "display_name": "Momcozy Air 1 Ultra-Slim Discreet Pump",
        "tactical_role": "discreet_challenger",
        "maternal_lifecycle": "return_to_work_12w_plus",
        "aov_usd": 249.99,
        "base_gross_margin_pct": 55.0,
        "tiktok_net_margin_pct": 23.0,
        "inventory_rate_pct": 95.0,
        "expected_180d_ltv_rmb": 1360.0,
        "amazon_halo_multiplier": 1.28,
        "insurance_eligible": True,
    },
    "V2": {
        "sku_code": "V2",
        "display_name": "Momcozy V2 Hospital-Grade Pocket Portable",
        "tactical_role": "clinical_specialist",
        "maternal_lifecycle": "postpartum_0_12w",
        "aov_usd": 179.99,
        "base_gross_margin_pct": 51.0,
        "tiktok_net_margin_pct": 21.5,
        "inventory_rate_pct": 93.0,
        "expected_180d_ltv_rmb": 1120.0,
        "amazon_halo_multiplier": 1.22,
        "insurance_eligible": True,
    },
    "JELLY_BRA": {
        "sku_code": "JELLY_BRA",
        "display_name": "Momcozy Jelly Strip Seamless Nursing Bra (2-Pack)",
        "tactical_role": "trimester_ltv_entry",
        "maternal_lifecycle": "pregnancy_28_38w",
        "aov_usd": 54.99,
        "base_gross_margin_pct": 63.0,
        "tiktok_net_margin_pct": 26.0,
        "inventory_rate_pct": 96.4,
        "expected_180d_ltv_rmb": 720.0,
        "amazon_halo_multiplier": 1.18,
        "insurance_eligible": False,
    },
}


# ==============================================================================
# Built-In Maternal Business Scenario Presets
# Built-in presets carry no SKU snapshot: switching scenarios must preserve live inventory/AOV.
# ==============================================================================
BUILTIN_SCENARIO_PRESETS: dict[str, dict[str, Any]] = {
    "daily_steady": {
        "preset_id": "daily_steady",
        "name": "日常稳健模式",
        "badge": "🛡️ AD-Agent 基准",
        "accent": "cyan",
        "is_builtin": True,
        "description": "严格遵循 Momcozy CEO 驾驶舱 ROAS 4.0 / CAC ¥150、TikTok 20% 净毛利红线与 Meta 80/20 14天标准赛马节奏，适合全年平销期稳健复利增长。",
        "highlights": ["Shopify ROAS 4.0x", "TikTok 毛利 ≥20%", "80/20 · 14天窗口", "库存锁 90%"],
        "params": copy.deepcopy(DEFAULT_SCALAR_VALUES),
        "skus": None,
    },
    "peak_promo_scale": {
        "preset_id": "peak_promo_scale",
        "name": "黑五 / Prime Day 大促放量模式",
        "badge": "🚀 Q4/大促冲量",
        "accent": "brand",
        "is_builtin": True,
        "description": "面向黑五、Prime Day 与母亲节脉冲窗口：适度放宽前端 ROAS/CAC 抢占高转化流量，85% 预算聚焦赢家，测新与毕业压缩至 7 天，同时将安全库存锁上调至 92% 防爆单断货。",
        "highlights": ["Shopify ROAS 3.3x", "Scaling 85% (+25%/5d)", "7天快测 · 12h冷却", "库存锁 ↑92%"],
        "params": {
            **copy.deepcopy(DEFAULT_SCALAR_VALUES),
            "ceo_roas_green_min": 3.5,
            "ceo_roas_yellow_min": 2.6,
            "ceo_cac_ceiling_rmb": 185.0,
            "shopify_target_roas": 3.3,
            "shopify_min_margin_pct": 32.0,
            "tiktok_target_roas": 6.5,
            "tiktok_min_margin_pct": 18.0,
            "min_inventory_safe_pct": 92.0,
            "scaling_budget_ratio": 0.85,
            "tcpl_slot_window_days": 7,
            "graduation_min_days": 7,
            "safe_5d_scale_step_pct": 25.0,
            "cooldown_min_hours": 12,
        },
        "skus": None,
    },
    "tiktok_profit_defense": {
        "preset_id": "tiktok_profit_defense",
        "name": "TikTok 利润保卫模式",
        "badge": "💎 OGSM 高压止血",
        "accent": "amber",
        "is_builtin": True,
        "description": "专治 TikTok 低毛利问题渠道（16.7% 现状）：将净毛利硬红线上提至 22%、目标 ROAS 提至 9.0x、2日止血线提至 1.8x，1.2× TCPL 即触发止损并提高 3s 视频钩子准入门槛。",
        "highlights": ["TikTok ROAS 9.0x", "TT 净毛利 ≥22%", "止血 1.8x / 1.2×TCPL", "3s 钩子 ≥28%"],
        "params": {
            **copy.deepcopy(DEFAULT_SCALAR_VALUES),
            "ceo_roas_green_min": 4.2,
            "ceo_cac_ceiling_rmb": 135.0,
            "shopify_target_roas": 4.3,
            "tiktok_target_roas": 9.0,
            "tiktok_stop_loss_roas_2d": 1.80,
            "tiktok_min_margin_pct": 22.0,
            "scaling_budget_ratio": 0.85,
            "safe_5d_scale_step_pct": 15.0,
            "stoploss_spend_tcpl_mult": 1.2,
            "g5_hook_3s_min_pct": 28.0,
        },
        "skus": None,
    },
}


class RuntimeConfigManager:
    """Thread-safe runtime configuration store backed by one DuckDB singleton row."""

    _SKU_NUMERIC_BOUNDS: dict[str, tuple[float, float]] = {
        "aov_usd": (1.0, 2000.0),
        "base_gross_margin_pct": (0.0, 95.0),
        "tiktok_net_margin_pct": (0.0, 95.0),
        "inventory_rate_pct": (0.0, 100.0),
        "expected_180d_ltv_rmb": (1.0, 20000.0),
        "amazon_halo_multiplier": (0.50, 3.0),
    }

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or settings.duckdb_path
        self._lock = threading.RLock()
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_table()
        self._params: dict[str, Any] = copy.deepcopy(DEFAULT_SCALAR_VALUES)
        self._skus: dict[str, dict[str, Any]] = copy.deepcopy(DEFAULT_SKU_PROFILES)
        self._active_preset_id = "daily_steady"
        self.reload()

    def _init_table(self) -> None:
        with DB_WRITE_LOCK, duckdb.connect(self.db_path) as con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS runtime_config (
                    config_id INTEGER PRIMARY KEY,
                    params_json VARCHAR,
                    skus_json VARCHAR
                );
                CREATE TABLE IF NOT EXISTS runtime_presets (
                    preset_id VARCHAR PRIMARY KEY,
                    name VARCHAR,
                    description VARCHAR,
                    badge VARCHAR,
                    is_builtin BOOLEAN,
                    params_json VARCHAR,
                    skus_json VARCHAR,
                    created_at VARCHAR
                );
                CREATE TABLE IF NOT EXISTS runtime_meta (
                    meta_id INTEGER PRIMARY KEY,
                    active_preset_id VARCHAR
                );
                """
            )

    @staticmethod
    def _finite_float(value: Any, field: str) -> float:
        try:
            result = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{field} 必须是有限数值") from exc
        if not math.isfinite(result):
            raise ValueError(f"{field} 不允许为 NaN 或 Infinity")
        return result

    def _validated_scalar_patch(self, params_patch: dict[str, Any] | None) -> dict[str, Any]:
        if not params_patch:
            return {}
        schema_by_key = {item["key"]: item for item in PARAMETER_SCHEMA}
        unknown = sorted(k for k in params_patch if k not in schema_by_key)
        if unknown:
            raise ValueError(f"未知运行时参数: {', '.join(unknown)}")
        validated: dict[str, Any] = {}
        for key, raw in params_patch.items():
            meta = schema_by_key[key]
            value = self._finite_float(raw, key)
            if value < float(meta["min"]) or value > float(meta["max"]):
                raise ValueError(f"{key} 超出允许范围 [{meta['min']}, {meta['max']}]: {value}")
            validated[key] = int(round(value)) if meta["type"] == "int" else round(value, 6)
        return validated

    def _validated_sku_patch(self, skus_patch: list[dict[str, Any]] | None) -> dict[str, dict[str, Any]]:
        if not skus_patch:
            return {}
        validated: dict[str, dict[str, Any]] = {}
        unknown_codes: list[str] = []
        for row in skus_patch:
            code = str(row.get("sku_code", "")).upper()
            if code not in self._skus:
                unknown_codes.append(code or "<empty>")
                continue
            patch: dict[str, Any] = {}
            for field, (min_v, max_v) in self._SKU_NUMERIC_BOUNDS.items():
                if field in row and row[field] is not None:
                    value = self._finite_float(row[field], f"{code}.{field}")
                    if value < min_v or value > max_v:
                        raise ValueError(f"{code}.{field} 超出允许范围 [{min_v}, {max_v}]: {value}")
                    patch[field] = round(value, 2)
            if "insurance_eligible" in row:
                patch["insurance_eligible"] = bool(row["insurance_eligible"])
            validated[code] = patch
        if unknown_codes:
            raise ValueError(f"未知 SKU 编码: {', '.join(sorted(set(unknown_codes)))}")
        return validated

    def _db_signature(self) -> tuple[int, int, int, int]:
        db_file = Path(self.db_path)
        wal_file = Path(f"{self.db_path}.wal")
        db_st = db_file.stat() if db_file.exists() else None
        wal_st = wal_file.stat() if wal_file.exists() else None
        return (
            db_st.st_mtime_ns if db_st else 0,
            db_st.st_size if db_st else 0,
            wal_st.st_mtime_ns if wal_st else 0,
            wal_st.st_size if wal_st else 0,
        )

    def _sync_if_db_changed(self) -> None:
        with self._lock:
            signature = self._db_signature()
            if getattr(self, "_last_db_sig", None) != signature:
                self.reload()

    def reload(self) -> None:
        with self._lock:
            params = copy.deepcopy(DEFAULT_SCALAR_VALUES)
            skus = copy.deepcopy(DEFAULT_SKU_PROFILES)
            with duckdb.connect(self.db_path) as con:
                row = con.execute("SELECT params_json, skus_json FROM runtime_config WHERE config_id = 1").fetchone()
                meta = con.execute("SELECT active_preset_id FROM runtime_meta WHERE meta_id = 1").fetchone()
            if row:
                if row[0]:
                    loaded_params = json.loads(row[0])
                    for key, value in loaded_params.items():
                        if key in params and isinstance(value, (int, float)) and math.isfinite(float(value)):
                            params[key] = value
                if row[1]:
                    loaded_skus = json.loads(row[1])
                    for sku_code, sku_data in loaded_skus.items():
                        if sku_code in skus and isinstance(sku_data, dict):
                            merged = {**skus[sku_code], **sku_data}
                            if all(
                                math.isfinite(float(merged[field]))
                                for field in self._SKU_NUMERIC_BOUNDS
                            ):
                                skus[sku_code] = merged
            self._params = params
            self._skus = skus
            self._active_preset_id = str(meta[0]) if meta and meta[0] else "daily_steady"
            self._last_db_sig = self._db_signature()

    def _persist_values(self, params: dict[str, Any], skus: dict[str, dict[str, Any]]) -> None:
        payload_params = json.dumps(params, ensure_ascii=False, allow_nan=False)
        payload_skus = json.dumps(skus, ensure_ascii=False, allow_nan=False)
        with DB_WRITE_LOCK, duckdb.connect(self.db_path) as con:
            con.execute("INSERT OR REPLACE INTO runtime_config VALUES (1, ?, ?)", [payload_params, payload_skus])
            con.execute("INSERT OR REPLACE INTO runtime_meta VALUES (1, ?)", [self._active_preset_id])

    def get_params(self) -> dict[str, Any]:
        self._sync_if_db_changed()
        with self._lock:
            return dict(self._params)

    def get_skus(self) -> dict[str, dict[str, Any]]:
        self._sync_if_db_changed()
        with self._lock:
            return copy.deepcopy(self._skus)

    def get_full_payload(self) -> dict[str, Any]:
        self._sync_if_db_changed()
        with self._lock:
            enriched_schema = []
            for item in PARAMETER_SCHEMA:
                key = item["key"]
                current = self._params[key]
                enriched_schema.append({**item, "value": current, "is_modified": current != item["default"]})
            presets = self.list_presets()
            active_obj = next((p for p in presets if p["preset_id"] == self._active_preset_id), None)
            return {
                "active_preset_id": self._active_preset_id,
                "active_preset_name": active_obj["name"] if active_obj else "自定义微调中 (未另存预设)",
                "params": dict(self._params),
                "defaults": copy.deepcopy(DEFAULT_SCALAR_VALUES),
                "schema": enriched_schema,
                "skus": list(copy.deepcopy(self._skus).values()),
                "sku_defaults": list(DEFAULT_SKU_PROFILES.values()),
                "presets": presets,
            }

    def get_active_preset_id(self) -> str:
        self._sync_if_db_changed()
        with self._lock:
            return self._active_preset_id

    def snapshot_state(self) -> dict[str, Any]:
        """Capture the complete active scalar/SKU/preset state for short-lived temporary overrides."""
        self._sync_if_db_changed()
        with self._lock:
            return {
                "params": copy.deepcopy(self._params),
                "skus": copy.deepcopy(self._skus),
                "active_preset_id": self._active_preset_id,
            }

    def restore_snapshot(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        """Restore a snapshot produced by snapshot_state(); intended for bounded CLI temporary preset scopes."""
        if not isinstance(snapshot, dict):
            raise ValueError("Runtime config snapshot must be a dict")
        params_raw = snapshot.get("params")
        skus_raw = snapshot.get("skus")
        active_preset_id = str(snapshot.get("active_preset_id") or "daily_steady")
        if not isinstance(params_raw, dict) or not isinstance(skus_raw, dict):
            raise ValueError("Runtime config snapshot is missing params or skus")

        self._sync_if_db_changed()
        with self._lock:
            validated_params = self._validated_scalar_patch(params_raw)
            if set(validated_params) != set(DEFAULT_SCALAR_VALUES):
                raise ValueError("Runtime config snapshot params must contain the complete scalar parameter set")
            sku_rows = []
            next_skus: dict[str, dict[str, Any]] = {}
            for code, row in skus_raw.items():
                if code not in DEFAULT_SKU_PROFILES or not isinstance(row, dict):
                    raise ValueError(f"Runtime config snapshot contains unknown SKU '{code}'")
                merged = copy.deepcopy(row)
                merged["sku_code"] = code
                sku_rows.append(merged)
                next_skus[code] = merged
            validated_skus = self._validated_sku_patch(sku_rows)
            for code, patch in validated_skus.items():
                next_skus[code].update(patch)
            if set(next_skus) != set(DEFAULT_SKU_PROFILES):
                raise ValueError("Runtime config snapshot must contain the complete SKU matrix")

            self._active_preset_id = active_preset_id
            self._persist_values(validated_params, next_skus)
            self._params = validated_params
            self._skus = copy.deepcopy(next_skus)
            self._last_db_sig = self._db_signature()
        return self.get_full_payload()

    def list_presets(self) -> list[dict[str, Any]]:
        self._sync_if_db_changed()
        with self._lock:
            presets: list[dict[str, Any]] = []
            for pid, preset in BUILTIN_SCENARIO_PRESETS.items():
                diffs = {k: v for k, v in preset["params"].items() if v != DEFAULT_SCALAR_VALUES[k]}
                presets.append({
                    "preset_id": pid,
                    "name": preset["name"],
                    "badge": preset["badge"],
                    "accent": preset["accent"],
                    "description": preset["description"],
                    "highlights": preset["highlights"],
                    "is_builtin": True,
                    "includes_skus": False,
                    "is_active": self._active_preset_id == pid,
                    "diff_vs_default": diffs,
                    "params": copy.deepcopy(preset["params"]),
                })
            with duckdb.connect(self.db_path) as con:
                rows = con.execute(
                    "SELECT preset_id, name, description, badge, params_json, skus_json, created_at "
                    "FROM runtime_presets WHERE is_builtin = FALSE ORDER BY created_at DESC"
                ).fetchall()
            for pid, name, desc, badge, params_json, skus_json, created_at in rows:
                params = json.loads(params_json) if params_json else copy.deepcopy(DEFAULT_SCALAR_VALUES)
                skus = json.loads(skus_json) if skus_json else None
                diffs = {k: v for k, v in params.items() if k in DEFAULT_SCALAR_VALUES and v != DEFAULT_SCALAR_VALUES[k]}
                highlights = [f"{k}={v}" for k, v in list(diffs.items())[:3]] or ["与默认红线一致"]
                if skus is not None:
                    highlights.append("含6大SKU快照")
                presets.append({
                    "preset_id": pid,
                    "name": name,
                    "badge": badge or "⭐ 自定义预设",
                    "accent": "green",
                    "description": desc or f"用户自定义经营配置快照（创建于 {created_at}）",
                    "highlights": highlights,
                    "is_builtin": False,
                    "includes_skus": skus is not None,
                    "created_at": created_at,
                    "is_active": self._active_preset_id == pid,
                    "diff_vs_default": diffs,
                    "params": params,
                })
            return presets

    def _load_preset_target(self, preset_id: str) -> tuple[str, dict[str, Any], dict[str, dict[str, Any]] | None]:
        if preset_id in BUILTIN_SCENARIO_PRESETS:
            preset = BUILTIN_SCENARIO_PRESETS[preset_id]
            return preset["name"], copy.deepcopy(preset["params"]), None
        with duckdb.connect(self.db_path) as con:
            row = con.execute("SELECT name, params_json, skus_json FROM runtime_presets WHERE preset_id = ?", [preset_id]).fetchone()
        if not row:
            raise KeyError(f"Preset '{preset_id}' not found")
        params = json.loads(row[1]) if row[1] else {}
        skus = json.loads(row[2]) if row[2] else None
        return str(row[0]), params, skus

    def apply_preset(self, preset_id: str, dry_run: bool = False) -> dict[str, Any]:
        self._sync_if_db_changed()
        with self._lock:
            preset_name, target_params_raw, target_skus = self._load_preset_target(preset_id)
            target_params = self._validated_scalar_patch(target_params_raw)
            schema_by_key = {item["key"]: item for item in PARAMETER_SCHEMA}
            changes = []
            for key, new_value in target_params.items():
                if self._params.get(key) != new_value:
                    changes.append({
                        "key": key,
                        "label": schema_by_key[key]["label"],
                        "before": self._params.get(key),
                        "after": new_value,
                        "unit": schema_by_key[key]["unit"],
                    })
            if dry_run:
                return {
                    "status": "dry_run_preview",
                    "preset_id": preset_id,
                    "preset_name": preset_name,
                    "will_update_skus": target_skus is not None,
                    "planned_changes": changes,
                }
            next_params = {**self._params, **target_params}
            next_skus = copy.deepcopy(self._skus)
            if target_skus is not None:
                for code, sku_data in target_skus.items():
                    if code in next_skus and isinstance(sku_data, dict):
                        merged = {**next_skus[code], **sku_data}
                        validated = self._validated_sku_patch([merged]).get(code, {})
                        merged.update(validated)
                        next_skus[code] = merged
            self._active_preset_id = preset_id
            self._persist_values(next_params, next_skus)
            self._params = next_params
            self._skus = next_skus
            self._last_db_sig = self._db_signature()
        return {
            "status": "preset_applied",
            "preset_id": preset_id,
            "preset_name": preset_name,
            "changes_applied": changes,
            "skus_restored_from_preset": target_skus is not None,
            "payload": self.get_full_payload(),
        }

    def save_custom_preset(
        self,
        name: str,
        description: str = "",
        include_skus: bool = True,
        preset_id: str = "",
        params_override: dict[str, Any] | None = None,
        skus_override: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Preset name cannot be empty")
        if params_override or skus_override:
            self.update(params_patch=params_override, skus_patch=skus_override)
        self._sync_if_db_changed()
        with self._lock:
            if preset_id:
                pid = re.sub(r"[^a-zA-Z0-9_-]+", "_", preset_id.strip()).lower()
            else:
                ascii_slug = re.sub(r"[^a-z0-9]+", "_", clean_name.lower()).strip("_")
                short_hash = hashlib.sha1(f"{clean_name}-{dt.datetime.now().isoformat()}".encode("utf-8")).hexdigest()[:6]
                pid = f"custom_{ascii_slug}_{short_hash}" if ascii_slug else f"custom_{short_hash}"
            if not pid:
                raise ValueError("Preset id cannot be empty")
            if pid in BUILTIN_SCENARIO_PRESETS:
                raise ValueError(f"Cannot overwrite built-in preset '{pid}'")
            created_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
            params_json = json.dumps(self._params, ensure_ascii=False, allow_nan=False)
            skus_json = json.dumps(self._skus, ensure_ascii=False, allow_nan=False) if include_skus else None
            with DB_WRITE_LOCK, duckdb.connect(self.db_path) as con:
                con.execute("INSERT OR REPLACE INTO runtime_presets VALUES (?, ?, ?, ?, FALSE, ?, ?, ?)", [pid, clean_name, description.strip(), "⭐ 自定义预设", params_json, skus_json, created_at])
            self._active_preset_id = pid
            self._persist_values(self._params, self._skus)
            self._last_db_sig = self._db_signature()
        return {"status": "custom_preset_saved", "preset_id": pid, "name": clean_name, "includes_skus": include_skus, "created_at": created_at, "payload": self.get_full_payload()}

    def delete_custom_preset(self, preset_id: str) -> dict[str, Any]:
        self._sync_if_db_changed()
        with self._lock:
            if preset_id in BUILTIN_SCENARIO_PRESETS:
                raise ValueError(f"Built-in preset '{preset_id}' is protected and cannot be deleted.")
            with DB_WRITE_LOCK, duckdb.connect(self.db_path) as con:
                exists = con.execute("SELECT 1 FROM runtime_presets WHERE preset_id = ?", [preset_id]).fetchone()
                if not exists:
                    raise KeyError(f"Custom preset '{preset_id}' not found")
                con.execute("DELETE FROM runtime_presets WHERE preset_id = ?", [preset_id])
            if self._active_preset_id == preset_id:
                self._active_preset_id = "custom_unsaved"
                self._persist_values(self._params, self._skus)
            self._last_db_sig = self._db_signature()
        return {"status": "custom_preset_deleted", "preset_id": preset_id, "payload": self.get_full_payload()}

    def update(self, params_patch: dict[str, Any] | None = None, skus_patch: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        self._sync_if_db_changed()
        with self._lock:
            scalar_patch = self._validated_scalar_patch(params_patch)
            sku_patch = self._validated_sku_patch(skus_patch)
            next_params = {**self._params, **scalar_patch}
            next_skus = copy.deepcopy(self._skus)
            for code, patch in sku_patch.items():
                next_skus[code].update(patch)
            self._active_preset_id = "custom_unsaved"
            self._persist_values(next_params, next_skus)
            self._params = next_params
            self._skus = next_skus
            self._last_db_sig = self._db_signature()
        return self.get_full_payload()

    def reset_defaults(self) -> dict[str, Any]:
        self._sync_if_db_changed()
        with self._lock:
            params = copy.deepcopy(DEFAULT_SCALAR_VALUES)
            skus = copy.deepcopy(DEFAULT_SKU_PROFILES)
            self._active_preset_id = "daily_steady"
            self._persist_values(params, skus)
            self._params = params
            self._skus = skus
            self._last_db_sig = self._db_signature()
        return self.get_full_payload()

runtime_config = RuntimeConfigManager()


def get_param(key: str) -> Any:
    return runtime_config.get_params()[key]
