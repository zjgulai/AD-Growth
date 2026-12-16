import json
from pathlib import Path
from typing import Any
import duckdb
from ad_growth.classifier import BatchTelemetry, ClassifiedAdRow
from ad_growth.db_lock import DB_WRITE_LOCK
from ad_growth.config import settings
from ad_growth.decision_engine import LiveAdPerformance
from ad_growth.runtime_config import runtime_config
from ad_growth.workspace_slots import current_slot, slot_db_path


class AdGrowthStore:
    def __init__(self, db_path: str | None = None) -> None:
        self._root_db_path = str(db_path or settings.duckdb_path)
        self._initialized_slot_paths: set[str] = {self._root_db_path}
        Path(self._root_db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db_at(self._root_db_path)

    @property
    def root_db_path(self) -> str:
        return self._root_db_path

    @property
    def db_path(self) -> str:
        slot = current_slot()
        if slot == "na_main":
            return self._root_db_path
        path = slot_db_path(self._root_db_path, slot)
        if path not in self._initialized_slot_paths:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            with DB_WRITE_LOCK:
                if path not in self._initialized_slot_paths:
                    self._init_db_at(path)
                    self._initialized_slot_paths.add(path)
        return path

    def _conn(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(self.db_path)

    def _init_db(self) -> None:
        self._init_db_at(self.db_path)

    def _init_db_at(self, db_path: str) -> None:
        with DB_WRITE_LOCK, duckdb.connect(db_path) as con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS analyzed_ads (
                    ad_id VARCHAR PRIMARY KEY,
                    brand VARCHAR,
                    days_active INTEGER,
                    variant_count INTEGER,
                    longevity_tier VARCHAR,
                    signal_weight DOUBLE,
                    media_type VARCHAR,
                    media_url VARCHAR,
                    headline VARCHAR,
                    body_copy VARCHAR,
                    cta_text VARCHAR,
                    visual_notes VARCHAR,
                    landing_page_url VARCHAR,
                    lp_hero_text VARCHAR,
                    hook_archetype VARCHAR,
                    creative_format VARCHAR,
                    offer_type VARCHAR,
                    offer_strength DOUBLE,
                    cta_intent VARCHAR,
                    awareness_stage VARCHAR,
                    funnel_layer VARCHAR,
                    hook_specificity INTEGER,
                    credibility_score INTEGER,
                    claim_risk VARCHAR,
                    message_match VARCHAR,
                    pain_point_cluster VARCHAR,
                    maternal_persona VARCHAR,
                    trust_insurance_lever VARCHAR,
                    competitor_product_line VARCHAR,
                    momcozy_counter_line VARCHAR,
                    action_recommendation VARCHAR,
                    latency_ms DOUBLE,
                    cost_usd DOUBLE,
                    engine_mode VARCHAR
                );
                CREATE TABLE IF NOT EXISTS telemetry_runs (
                    run_id INTEGER,
                    total_input_ads INTEGER,
                    unique_analyzed_ads INTEGER,
                    dedup_saved_ads INTEGER,
                    typed_judgements INTEGER,
                    elapsed_sec DOUBLE,
                    judgements_per_sec DOUBLE,
                    total_cost_usd DOUBLE,
                    engine_mode VARCHAR
                );
                CREATE TABLE IF NOT EXISTS meta_performance_ads (
                    ad_id VARCHAR PRIMARY KEY,
                    sku_code VARCHAR,
                    channel VARCHAR,
                    campaign_role VARCHAR,
                    days_running INTEGER,
                    spend_usd DOUBLE,
                    conversions INTEGER,
                    qualified_conversions INTEGER,
                    revenue_usd DOUBLE,
                    gtm_fee_usd DOUBLE,
                    hook_3s_rate_pct DOUBLE,
                    thruplay_rate_pct DOUBLE,
                    link_ctr_pct DOUBLE,
                    peak_link_ctr_pct DOUBLE,
                    cpm_usd DOUBLE,
                    frequency DOUBLE,
                    lpv_rate_pct DOUBLE,
                    lcp_sec DOUBLE,
                    atc_rate_pct DOUBLE,
                    ic_to_atc_rate_pct DOUBLE,
                    pur_to_ic_rate_pct DOUBLE,
                    hours_since_last_change INTEGER,
                    message_match VARCHAR,
                    headline VARCHAR
                );
                CREATE TABLE IF NOT EXISTS meta_import_audit (
                    audit_id INTEGER PRIMARY KEY,
                    report_json VARCHAR
                );
                CREATE TABLE IF NOT EXISTS l0_reconciliation (
                    rec_id INTEGER PRIMARY KEY,
                    report_json VARCHAR
                );
                CREATE TABLE IF NOT EXISTS meta_performance_batches (
                    batch_id VARCHAR PRIMARY KEY, created_at VARCHAR, source_filename VARCHAR,
                    detected_currency VARCHAR, ads_count INTEGER, total_spend_usd DOUBLE,
                    total_revenue_usd DOUBLE, total_conversions INTEGER, exec_roas DOUBLE,
                    ceo_halo_mer DOUBLE, ceo_full_cac_rmb DOUBLE, avg_lpv_rate_pct DOUBLE, summary_json VARCHAR
                );
                CREATE TABLE IF NOT EXISTS action_logs (
                    log_id VARCHAR PRIMARY KEY, created_at VARCHAR, operator VARCHAR, market VARCHAR,
                    channel VARCHAR, sku_code VARCHAR, ad_id VARCHAR, campaign_role VARCHAR, priority VARCHAR,
                    automation_level VARCHAR, anomaly VARCHAR, root_cause_layer VARCHAR, action_type VARCHAR,
                    action_detail VARCHAR, baseline_spend_usd DOUBLE, baseline_cpa_usd DOUBLE, baseline_roas DOUBLE,
                    review_status VARCHAR, review_checked_at VARCHAR, post_cpa_usd DOUBLE, rollback_reason VARCHAR
                );
                CREATE TABLE IF NOT EXISTS t6_channel_snapshots (
                    snap_id INTEGER PRIMARY KEY, source_filename VARCHAR, uploaded_at VARCHAR, tracks_json VARCHAR
                );
                CREATE TABLE IF NOT EXISTS amazon_search_term_snapshots (
                    snap_id INTEGER PRIMARY KEY, source_filename VARCHAR, uploaded_at VARCHAR, result_json VARCHAR
                );
                CREATE TABLE IF NOT EXISTS creator_affiliate_snapshots (
                    snap_id INTEGER PRIMARY KEY, source_filename VARCHAR, uploaded_at VARCHAR, result_json VARCHAR
                );
                CREATE TABLE IF NOT EXISTS sku_health_snapshots (
                    snap_id INTEGER PRIMARY KEY, source_filename VARCHAR, uploaded_at VARCHAR, result_json VARCHAR
                );
                CREATE TABLE IF NOT EXISTS compliance_audit_logs (
                    audit_id VARCHAR PRIMARY KEY, created_at VARCHAR, operator VARCHAR, market VARCHAR,
                    sku_code VARCHAR, asset_type VARCHAR, verdict VARCHAR, infant_escalation BOOLEAN,
                    blocked_gates_json VARCHAR, snippet VARCHAR, can_publish_auto BOOLEAN,
                    blocking_gates_json VARCHAR, gates_json VARCHAR, input_snippet VARCHAR,
                    source VARCHAR, is_creator_ugc BOOLEAN, infant_on_camera BOOLEAN
                );
                """
            )
            existing = {r[1] for r in con.execute("PRAGMA table_info('compliance_audit_logs')").fetchall()}
            compliance_columns = {
                "operator": "VARCHAR", "infant_escalation": "BOOLEAN", "blocked_gates_json": "VARCHAR",
                "snippet": "VARCHAR", "can_publish_auto": "BOOLEAN", "blocking_gates_json": "VARCHAR",
                "gates_json": "VARCHAR", "input_snippet": "VARCHAR", "source": "VARCHAR",
                "is_creator_ugc": "BOOLEAN", "infant_on_camera": "BOOLEAN",
            }
            for column, column_type in compliance_columns.items():
                if column not in existing:
                    con.execute(f"ALTER TABLE compliance_audit_logs ADD COLUMN {column} {column_type}")

    def save_l0_reconciliation(self, report_dict: dict[str, Any]) -> None:
        with DB_WRITE_LOCK, self._conn() as con:
            con.execute("DELETE FROM l0_reconciliation WHERE rec_id = 1;")
            con.execute("INSERT INTO l0_reconciliation VALUES (1, ?)", [json.dumps(report_dict, ensure_ascii=False)])

    def load_l0_reconciliation(self) -> dict[str, Any] | None:
        with self._conn() as con:
            row = con.execute("SELECT report_json FROM l0_reconciliation WHERE rec_id = 1").fetchone()
        return json.loads(row[0]) if row and row[0] else None

    def clear_l0_reconciliation(self) -> None:
        with DB_WRITE_LOCK, self._conn() as con:
            con.execute("DELETE FROM l0_reconciliation WHERE rec_id = 1;")

    def lookup_message_match_map(self) -> dict[str, str]:
        with self._conn() as con:
            rows = con.execute("SELECT ad_id, headline, message_match FROM analyzed_ads").fetchall()
        out: dict[str, str] = {}
        for ad_id, headline, mm in rows:
            if ad_id:
                out[str(ad_id).lower()] = mm
            if headline:
                out[str(headline).lower()] = mm
        return out

    def lookup_historical_peak_ctr_map(self) -> dict[str, float]:
        with self._conn() as con:
            rows = con.execute("SELECT ad_id, peak_link_ctr_pct FROM meta_performance_ads").fetchall()
        return {str(r[0]).lower(): float(r[1] or 0.0) for r in rows if r[0]}

    def save_meta_performance_ads(self, rows: list[LiveAdPerformance], report_dict: dict[str, Any]) -> None:
        hist = self.lookup_historical_peak_ctr_map()
        with DB_WRITE_LOCK, self._conn() as con:
            con.execute("DELETE FROM meta_performance_ads;")
            for a in rows:
                best_peak = max(a.peak_link_ctr_pct, a.link_ctr_pct, hist.get(a.ad_id.lower(), 0.0))
                vals = [
                    a.ad_id,
                    a.sku_code,
                    a.channel,
                    a.campaign_role,
                    a.days_running,
                    a.spend_usd,
                    a.conversions,
                    a.qualified_conversions,
                    a.revenue_usd,
                    a.gtm_fee_usd,
                    a.hook_3s_rate_pct,
                    a.thruplay_rate_pct,
                    a.link_ctr_pct,
                    best_peak,
                    a.cpm_usd,
                    a.frequency,
                    a.lpv_rate_pct,
                    a.lcp_sec,
                    a.atc_rate_pct,
                    a.ic_to_atc_rate_pct,
                    a.pur_to_ic_rate_pct,
                    a.hours_since_last_change,
                    a.message_match,
                    a.headline,
                ]
                placeholders = ", ".join(["?"] * len(vals))
                con.execute(f"INSERT OR REPLACE INTO meta_performance_ads VALUES ({placeholders})", vals)
            con.execute("DELETE FROM meta_import_audit;")
            con.execute("INSERT INTO meta_import_audit VALUES (1, ?)", [json.dumps(report_dict, ensure_ascii=False)])

    def load_meta_performance_ads(self) -> tuple[list[LiveAdPerformance] | None, dict[str, Any] | None]:
        with self._conn() as con:
            cur = con.execute("SELECT * FROM meta_performance_ads ORDER BY spend_usd DESC")
            cols = [d[0] for d in cur.description]
            raw_rows = cur.fetchall()
            audit_row = con.execute("SELECT report_json FROM meta_import_audit WHERE audit_id = 1").fetchone()
        if not raw_rows:
            return None, None
        perf = [LiveAdPerformance(**dict(zip(cols, r))) for r in raw_rows]
        audit = json.loads(audit_row[0]) if audit_row and audit_row[0] else {"mode": "uploaded_meta_csv"}
        return perf, audit

    def clear_meta_performance_ads(self) -> None:
        with DB_WRITE_LOCK, self._conn() as con:
            con.execute("DELETE FROM meta_performance_ads;")
            con.execute("DELETE FROM meta_import_audit;")

    def save_batch(self, rows: list[ClassifiedAdRow], telemetry: BatchTelemetry, replace: bool = True) -> None:
        with DB_WRITE_LOCK, self._conn() as con:
            if replace:
                con.execute("DELETE FROM analyzed_ads;")
            for r in rows:
                j = r.judgement
                raw = r.raw
                vals = [
                    raw.ad_id,
                    raw.brand,
                    raw.days_active,
                    raw.variant_count,
                    r.longevity_tier,
                    r.signal_weight,
                    raw.media_type,
                    raw.media_url,
                    raw.headline,
                    raw.body_copy,
                    raw.cta_text,
                    raw.visual_notes,
                    raw.landing_page_url,
                    raw.lp_hero_text,
                    j.hook_archetype,
                    j.creative_format,
                    j.offer_type,
                    j.offer_strength,
                    j.cta_intent,
                    j.awareness_stage,
                    j.funnel_layer,
                    j.hook_specificity,
                    j.credibility_score,
                    j.claim_risk,
                    j.message_match,
                    j.pain_point_cluster,
                    j.maternal_persona,
                    j.trust_insurance_lever,
                    j.competitor_product_line,
                    r.momcozy_counter_line,
                    j.action_recommendation,
                    r.latency_ms,
                    r.cost_usd,
                    r.engine_mode,
                ]
                placeholders = ", ".join(["?"] * len(vals))
                con.execute(f"INSERT OR REPLACE INTO analyzed_ads VALUES ({placeholders})", vals)
            con.execute("DELETE FROM telemetry_runs;")
            con.execute(
                "INSERT INTO telemetry_runs VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    telemetry.total_input_ads,
                    telemetry.unique_analyzed_ads,
                    telemetry.dedup_saved_ads,
                    telemetry.typed_judgements,
                    telemetry.elapsed_sec,
                    telemetry.judgements_per_sec,
                    telemetry.total_cost_usd,
                    telemetry.engine_mode,
                ],
            )

    def count_ads(self) -> int:
        with self._conn() as con:
            row = con.execute("SELECT COUNT(*) FROM analyzed_ads").fetchone()
            return int(row[0]) if row else 0

    def get_telemetry(self) -> dict[str, Any]:
        with self._conn() as con:
            row = con.execute("SELECT * FROM telemetry_runs LIMIT 1").fetchone()
            brand_cnt = con.execute("SELECT COUNT(DISTINCT brand) FROM analyzed_ads").fetchone()[0]
            mismatch_cnt = con.execute(
                "SELECT COUNT(*) FROM analyzed_ads WHERE message_match != 'MATCHES' OR claim_risk = 'high_fda_medical_risk'"
            ).fetchone()[0]
            if not row:
                return {"initialized": False, "brands_tracked": 0}
            return {
                "initialized": True,
                "total_input_ads": row[1],
                "unique_analyzed_ads": row[2],
                "dedup_saved_ads": row[3],
                "typed_judgements": row[4],
                "elapsed_sec": row[5],
                "judgements_per_sec": row[6],
                "total_cost_usd": row[7],
                "engine_mode": row[8],
                "brands_tracked": brand_cnt,
                "mismatch_alerts": mismatch_cnt,
            }

    def list_ads(
        self,
        brand: str | None = None,
        winners_only: bool = False,
        winner_min_days: int | None = None,
    ) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if brand and brand.lower() != "all":
            clauses.append("LOWER(brand) = LOWER(?)")
            params.append(brand)
        if winners_only:
            min_days = int(winner_min_days or runtime_config.get_params()["evergreen_winner_min_days"])
            clauses.append("days_active >= ?")
            params.append(min_days)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._conn() as con:
            cur = con.execute(
                f"SELECT * FROM analyzed_ads {where_sql} ORDER BY signal_weight DESC, days_active DESC",
                params,
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def get_mismatches(self, brand: str | None = None) -> list[dict[str, Any]]:
        params: list[Any] = []
        brand_filter = ""
        if brand and brand.lower() != "all":
            brand_filter = "AND LOWER(brand) = LOWER(?)"
            params.append(brand)
        with self._conn() as con:
            cur = con.execute(
                f"""
                SELECT ad_id, brand, days_active, headline, body_copy, cta_text,
                       landing_page_url, lp_hero_text, message_match, offer_type,
                       claim_risk, action_recommendation
                FROM analyzed_ads
                WHERE (message_match != 'MATCHES' OR claim_risk = 'high_fda_medical_risk')
                {brand_filter}
                ORDER BY CASE WHEN LOWER(brand) = 'momcozy' THEN 0 ELSE 1 END, days_active DESC
                """,
                params,
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def get_brand_fingerprint(self, brand: str = "Momcozy", weighted: bool = True) -> dict[str, Any]:
        weight_expr = "SUM(signal_weight)" if weighted else "COUNT(*)"
        dimensions = [
            "pain_point_cluster",
            "hook_archetype",
            "creative_format",
            "trust_insurance_lever",
            "maternal_persona",
        ]
        result: dict[str, Any] = {"brand": brand, "weighted": weighted, "distributions": {}}
        with self._conn() as con:
            total_row = con.execute(
                f"SELECT COUNT(*), COALESCE({weight_expr}, 0) FROM analyzed_ads WHERE LOWER(brand) = LOWER(?)",
                [brand],
            ).fetchone()
            ad_count, total_w = int(total_row[0]), float(total_row[1] or 1.0)
            mm_row = con.execute(
                """
                SELECT ROUND(100.0 * SUM(CASE WHEN message_match = 'MATCHES' THEN 1 ELSE 0 END) / GREATEST(COUNT(*), 1), 1)
                FROM analyzed_ads WHERE LOWER(brand) = LOWER(?)
                """,
                [brand],
            ).fetchone()
            result["ad_count"] = ad_count
            result["lp_match_rate"] = float(mm_row[0] or 0.0)

            for dim in dimensions:
                rows = con.execute(
                    f"""
                    SELECT {dim} AS label, COUNT(*) AS cnt, ROUND(100.0 * {weight_expr} / ?, 1) AS share_pct
                    FROM analyzed_ads
                    WHERE LOWER(brand) = LOWER(?)
                    GROUP BY {dim}
                    ORDER BY share_pct DESC
                    """,
                    [max(total_w, 0.001), brand],
                ).fetchall()
                result["distributions"][dim] = [
                    {"label": r[0], "count": int(r[1]), "pct": float(r[2])} for r in rows
                ]
        return result

    def discover_whitespace(self) -> list[dict[str, Any]]:
        """Ranks high-longevity competitor PainPoint x Persona cells where Momcozy is under-indexed."""
        with self._conn() as con:
            rows = con.execute(
                """
                SELECT
                    pain_point_cluster,
                    maternal_persona,
                    SUM(CASE WHEN LOWER(brand) != 'momcozy' THEN signal_weight ELSE 0 END) AS comp_weight,
                    SUM(CASE WHEN LOWER(brand) = 'momcozy' THEN signal_weight ELSE 0 END) AS mc_weight,
                    LIST(DISTINCT CASE WHEN LOWER(brand) != 'momcozy' THEN brand END) AS active_competitors,
                    MAX(days_active) AS max_proven_days,
                    ANY_VALUE(momcozy_counter_line) AS recommended_sku
                FROM analyzed_ads
                GROUP BY pain_point_cluster, maternal_persona
                HAVING comp_weight > 0
                ORDER BY (comp_weight * (1.0 - (mc_weight / (comp_weight + mc_weight + 0.01)))) DESC
                LIMIT 5
                """
            ).fetchall()

        opportunities: list[dict[str, Any]] = []
        for pain, persona, comp_w, mc_w, comps, max_days, sku in rows:
            total_w = comp_w + mc_w
            mc_share = round(100.0 * mc_w / total_w, 1) if total_w else 0.0
            opp_score = round(comp_w * (1.0 - mc_w / (total_w + 0.01)), 2)
            clean_comps = [c for c in (comps or []) if c]
            comp_str = "/".join(clean_comps) if clean_comps else "Competitors"
            opportunities.append(
                {
                    "pain_point_cluster": pain,
                    "maternal_persona": persona,
                    "opportunity_score": opp_score,
                    "momcozy_share_pct": mc_share,
                    "max_proven_days": int(max_days),
                    "dominant_competitors": clean_comps,
                    "recommended_momcozy_sku": sku,
                    "strategic_angle": (
                        f"{comp_str} dominates '{pain}' for '{persona}'. Counter immediately with {sku} "
                        f"pairing an extreme visual proof hook + above-the-fold $0 Insurance/FSA eligibility path."
                    ),
                }
            )
        return opportunities

    def generate_counter_brief(self, competitor: str, pain_point: str | None = None) -> dict[str, Any]:
        with self._conn() as con:
            if pain_point:
                row = con.execute(
                    """
                    SELECT brand, headline, body_copy, visual_notes, pain_point_cluster,
                           maternal_persona, hook_archetype, creative_format, days_active, momcozy_counter_line
                    FROM analyzed_ads
                    WHERE LOWER(brand) = LOWER(?) AND pain_point_cluster = ?
                    ORDER BY signal_weight DESC LIMIT 1
                    """,
                    [competitor, pain_point],
                ).fetchone()
            else:
                row = con.execute(
                    """
                    SELECT brand, headline, body_copy, visual_notes, pain_point_cluster,
                           maternal_persona, hook_archetype, creative_format, days_active, momcozy_counter_line
                    FROM analyzed_ads
                    WHERE LOWER(brand) = LOWER(?)
                    ORDER BY signal_weight DESC LIMIT 1
                    """,
                    [competitor],
                ).fetchone()

        if not row:
            return {"error": f"No reference ads found for {competitor}"}

        brand, headline, _body, _visual, pain, persona, _hook, _fmt, days, counter_sku = row
        scripts = {
            "cold_shield_heating": {
                "hook_0_3s": "Split-screen: $350 bulky heated pump receipt vs Momcozy M9 soft silicone + Milk-Boost app rhythm pouring a verified 150ml cup.",
                "voiceover": "Before dropping $350 on a heavy heated pump, watch how soft food-grade silicone seals naturally with body warmth—and your FSA/Insurance eligibility can be checked transparently!",
                "lp_requirement": "Hero H1 must highlight 'M9 App Rhythm Comfort + Check Insurance Eligibility' above Add-to-Cart.",
            },
            "noise_discretion": {
                "hook_0_3s": "Decibel meter below the verified 42dB Air 1 ceiling on an office desk during a live client call, followed by a sealed collector-cup pour with no overflow.",
                "voiceover": "Low-noise for back-to-work Zoom calls, without leaking when you bend down for your laptop bag.",
                "lp_requirement": "Dedicated Return-to-Work LP featuring verified low-noise acoustic proof + FSA/HSA instant reimbursement badge.",
            },
            "low_supply_suction": {
                "hook_0_3s": "Mom cutting the cord—leaving heavy blue wall tubing on the counter while holding a pocket-portable Momcozy pump built for hospital-grade emptying positioning.",
                "voiceover": "Exclusive pumpers don't have to stay chained to an outlet to protect their supply. Same hospital-grade emptiness, 100% pocket-portable.",
                "lp_requirement": "Include suction mmHg comparison chart + Aeroflow 60-second insurance verification button in hero.",
            },
        }
        chosen = scripts.get(
            pain,
            {
                "hook_0_3s": f"18-second extreme test comparing {brand}'s 9-piece wash/comfort hassle vs {counter_sku} effortless snap-and-pour.",
                "voiceover": f"We took everything moms loved about {brand}'s '{pain}' angle—and removed the price shock and daily friction with {counter_sku}.",
                "lp_requirement": "Ensure 1:1 message match between hook pain point, auto-applied promo code, and above-the-fold Insurance/FSA widget.",
            },
        )
        return {
            "target_competitor": brand,
            "proven_days_active": days,
            "competitor_reference_headline": headline,
            "pain_point_cluster": pain,
            "target_persona": persona,
            "momcozy_hero_sku": counter_sku,
            "recommended_format": "split_screen_comparison + extreme_product_demo",
            "visual_hook_first_3s": chosen["hook_0_3s"],
            "spoken_script_core": chosen["voiceover"],
            "landing_page_match_checklist": chosen["lp_requirement"],
            "fda_compliance_guardrail": "Avoid claiming treatment/prevention of mastitis or guaranteed medical milk volume increases; frame around comfort, natural letdown support, and verified suction specs.",
        }

    def record_meta_batch_snapshot(self, perf_rows, report_dict, account_summary=None):
        import datetime as dt, uuid
        spend=sum(float(a.spend_usd or 0) for a in perf_rows); rev=sum(float(a.revenue_usd or 0) for a in perf_rows); conv=sum(int(a.conversions or 0) for a in perf_rows)
        lp_rows=[a for a in perf_rows if float(a.lpv_rate_pct or 0)>0]; lp=sum(float(a.lpv_rate_pct)*float(a.spend_usd or 0) for a in lp_rows)/max(1e-9,sum(float(a.spend_usd or 0) for a in lp_rows)) if lp_rows else 0.0
        fx=float(runtime_config.get_params().get('usd_to_rmb_fx',7.2)); row={"batch_id":"","created_at":dt.datetime.now().isoformat(timespec="microseconds"),"source_filename":report_dict.get("filename",""),"detected_currency":report_dict.get("detected_currency","USD"),"ads_count":len(perf_rows),"total_spend_usd":round(spend,2),"total_revenue_usd":round(rev,2),"total_conversions":conv,"exec_roas":round(rev/max(1e-9,spend),3),"ceo_halo_mer":round((rev*1.15)/max(1e-9,spend),3),"ceo_full_cac_rmb":round((spend*fx)/max(1,conv),2),"avg_lpv_rate_pct":round(lp,2),"summary_json":json.dumps(account_summary or report_dict,ensure_ascii=False)}
        with DB_WRITE_LOCK,self._conn() as con:
            stamp=dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            for _ in range(32):
                candidate="BATCH-"+stamp+"-"+uuid.uuid4().hex[:4]
                if not con.execute('SELECT 1 FROM meta_performance_batches WHERE batch_id=?',[candidate]).fetchone():
                    row["batch_id"]=candidate; break
            else:
                raise RuntimeError('Unable to allocate unique meta batch id')
            con.execute('INSERT INTO meta_performance_batches VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',list(row.values()))
            con.execute('DELETE FROM meta_performance_batches WHERE batch_id IN (SELECT batch_id FROM meta_performance_batches ORDER BY created_at DESC OFFSET 30)')
        return row
    def list_meta_batches(self,limit=12):
        with self._conn() as con:
            cur=con.execute('SELECT * FROM meta_performance_batches ORDER BY created_at DESC LIMIT ?',[int(limit)]); cols=[d[0] for d in cur.description]; return [dict(zip(cols,r)) for r in cur.fetchall()]
    def compute_latest_batch_trend(self):
        rows=self.list_meta_batches(2)
        if len(rows)<2: return {"has_previous":False,"batches_count":len(rows)}
        c,p=rows[0],rows[1]
        return {"has_previous":True,"current_batch_id":c['batch_id'],"prev_batch_id":p['batch_id'],"prev_created_at":p['created_at'],"delta_exec_roas":round(c['exec_roas']-p['exec_roas'],3),"delta_ceo_halo_mer":round(c['ceo_halo_mer']-p['ceo_halo_mer'],3),"delta_ceo_full_cac_rmb":round(c['ceo_full_cac_rmb']-p['ceo_full_cac_rmb'],2),"delta_lpv_rate_pct":round(c['avg_lpv_rate_pct']-p['avg_lpv_rate_pct'],2)}
    def insert_action_log(self,row):
        cols=['log_id','created_at','operator','market','channel','sku_code','ad_id','campaign_role','priority','automation_level','anomaly','root_cause_layer','action_type','action_detail','baseline_spend_usd','baseline_cpa_usd','baseline_roas','review_status','review_checked_at','post_cpa_usd','rollback_reason']
        with DB_WRITE_LOCK,self._conn() as con: con.execute('INSERT OR REPLACE INTO action_logs VALUES ('+','.join(['?']*21)+')',[row.get(c) for c in cols])
        return row
    def list_action_logs(self,status='all',limit=100):
        q='SELECT * FROM action_logs'; args=[]
        if status!='all': q+=' WHERE review_status=?'; args.append(status)
        q+=' ORDER BY created_at DESC LIMIT ?'; args.append(int(limit))
        with self._conn() as con:
            cur=con.execute(q,args); cols=[d[0] for d in cur.description]; return [dict(zip(cols,r)) for r in cur.fetchall()]
    def get_action_log(self,log_id):
        with self._conn() as con:
            cur=con.execute('SELECT * FROM action_logs WHERE log_id=?',[log_id]); row=cur.fetchone()
            if not row: return None
            cols=[d[0] for d in cur.description]; return dict(zip(cols,row))
    def update_action_log_review(self,log_id,status,checked_at='',post_cpa=None,reason=''):
        with DB_WRITE_LOCK,self._conn() as con: con.execute('UPDATE action_logs SET review_status=?,review_checked_at=?,post_cpa_usd=?,rollback_reason=? WHERE log_id=?',[status,checked_at,post_cpa,reason,log_id])
    def save_t6_channels(self,tracks,filename=''):
        import datetime as dt
        with DB_WRITE_LOCK,self._conn() as con:
            con.execute('DELETE FROM t6_channel_snapshots'); con.execute('INSERT INTO t6_channel_snapshots VALUES (1,?,?,?)',[filename,dt.datetime.now().isoformat(timespec='seconds'),json.dumps(tracks,ensure_ascii=False)])
    def load_t6_channels(self):
        with self._conn() as con: r=con.execute('SELECT source_filename,uploaded_at,tracks_json FROM t6_channel_snapshots WHERE snap_id=1').fetchone()
        return (json.loads(r[2]),{"source_filename":r[0],"uploaded_at":r[1]}) if r else (None,None)
    def clear_t6_channels(self):
        with DB_WRITE_LOCK,self._conn() as con: con.execute('DELETE FROM t6_channel_snapshots')

    def _save_singleton_snapshot(self, table, result, filename=''):
        import datetime as dt
        if table not in {'amazon_search_term_snapshots','creator_affiliate_snapshots','sku_health_snapshots'}:
            raise ValueError('unsupported snapshot table')
        with DB_WRITE_LOCK,self._conn() as con:
            con.execute(f'DELETE FROM {table}')
            con.execute(f'INSERT INTO {table} VALUES (1,?,?,?)',[filename,dt.datetime.now().isoformat(timespec='seconds'),json.dumps(result,ensure_ascii=False,allow_nan=False)])

    def _load_singleton_snapshot(self, table):
        if table not in {'amazon_search_term_snapshots','creator_affiliate_snapshots','sku_health_snapshots'}:
            raise ValueError('unsupported snapshot table')
        with self._conn() as con: r=con.execute(f'SELECT source_filename,uploaded_at,result_json FROM {table} WHERE snap_id=1').fetchone()
        return (json.loads(r[2]),{'source_filename':r[0],'uploaded_at':r[1]}) if r else (None,None)

    def _clear_singleton_snapshot(self, table):
        if table not in {'amazon_search_term_snapshots','creator_affiliate_snapshots','sku_health_snapshots'}:
            raise ValueError('unsupported snapshot table')
        with DB_WRITE_LOCK,self._conn() as con: con.execute(f'DELETE FROM {table}')

    def save_amazon_ppc_analysis(self,result,filename=''):
        self._save_singleton_snapshot('amazon_search_term_snapshots',result,filename)
    def load_amazon_ppc_analysis(self):
        return self._load_singleton_snapshot('amazon_search_term_snapshots')
    def clear_amazon_ppc_analysis(self):
        self._clear_singleton_snapshot('amazon_search_term_snapshots')

    def save_creator_affiliate_analysis(self,result,filename=''):
        self._save_singleton_snapshot('creator_affiliate_snapshots',result,filename)
    def load_creator_affiliate_analysis(self):
        return self._load_singleton_snapshot('creator_affiliate_snapshots')
    def clear_creator_affiliate_analysis(self):
        self._clear_singleton_snapshot('creator_affiliate_snapshots')

    def save_sku_health_analysis(self,result,filename=''):
        self._save_singleton_snapshot('sku_health_snapshots',result,filename)
    def load_sku_health_analysis(self):
        return self._load_singleton_snapshot('sku_health_snapshots')
    def clear_sku_health_analysis(self):
        self._clear_singleton_snapshot('sku_health_snapshots')

    def save_entry_c_radar_run(self, result):
        from ad_growth.live_radar_store import save_entry_c_radar_run
        return save_entry_c_radar_run(self, result)

    def load_latest_entry_c_radar_run(self):
        from ad_growth.live_radar_store import load_latest_entry_c_radar_run
        return load_latest_entry_c_radar_run(self)

    def save_competitor_voc_snapshot(self, result, filename=''):
        from ad_growth.live_radar_store import save_competitor_voc_snapshot
        return save_competitor_voc_snapshot(self, result, filename)

    def load_competitor_voc_snapshot(self):
        from ad_growth.live_radar_store import load_competitor_voc_snapshot
        return load_competitor_voc_snapshot(self)

    def clear_competitor_voc_snapshot(self):
        from ad_growth.live_radar_store import clear_competitor_voc_snapshot
        return clear_competitor_voc_snapshot(self)

    def insert_compliance_audit_log(self, row):
        cols = [
            "audit_id", "created_at", "operator", "market", "sku_code", "asset_type", "verdict",
            "infant_escalation", "blocked_gates_json", "snippet", "can_publish_auto",
            "blocking_gates_json", "gates_json", "input_snippet", "source", "is_creator_ugc", "infant_on_camera",
        ]
        payload = dict(row)
        blocked = payload.get("blocked_gates_json", payload.get("blocking_gates_json", payload.get("blocked_gates", payload.get("blocking_gates", []))))
        gates = payload.get("gates_json", payload.get("gates", {}))
        snippet = payload.get("snippet", payload.get("input_snippet", ""))
        infant = payload.get("infant_escalation", payload.get("infant_escalation_triggered", payload.get("infant_on_camera", False)))
        payload["blocked_gates_json"] = blocked if isinstance(blocked, str) else json.dumps(blocked or [], ensure_ascii=False)
        payload["blocking_gates_json"] = payload["blocked_gates_json"]
        payload["gates_json"] = gates if isinstance(gates, str) else json.dumps(gates or {}, ensure_ascii=False)
        payload["snippet"] = str(snippet or "")[:280]
        payload["input_snippet"] = payload["snippet"]
        payload["infant_escalation"] = bool(infant)
        payload["infant_on_camera"] = bool(payload.get("infant_on_camera", infant))
        with DB_WRITE_LOCK, self._conn() as con:
            col_sql = ",".join(cols)
            con.execute(
                f"INSERT OR REPLACE INTO compliance_audit_logs ({col_sql}) VALUES (" + ",".join(["?"] * len(cols)) + ")",
                [payload.get(c) for c in cols],
            )
        return payload

    def list_compliance_audit_logs(self, market="all", sku_code="all", limit=30):
        clauses = []
        args = []
        if market and market != "all":
            clauses.append("market=?")
            args.append(market)
        if sku_code and sku_code != "all":
            clauses.append("sku_code=?")
            args.append(sku_code)
        q = "SELECT * FROM compliance_audit_logs"
        if clauses:
            q += " WHERE " + " AND ".join(clauses)
        q += " ORDER BY created_at DESC LIMIT ?"
        args.append(int(limit))
        with self._conn() as con:
            cur = con.execute(q, args)
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        for row in rows:
            try:
                row["blocked_gates"] = json.loads(row.get("blocked_gates_json") or "[]")
            except Exception:
                row["blocked_gates"] = []
            try:
                row["gates"] = json.loads(row.get("gates_json") or "{}")
            except Exception:
                row["gates"] = {}
            row["blocking_gates"] = list(row["blocked_gates"])
            row["infant_escalation_triggered"] = bool(row.get("infant_escalation"))
        return rows
