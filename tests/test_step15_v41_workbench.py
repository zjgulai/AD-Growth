import json
from pathlib import Path
from types import SimpleNamespace
from ad_growth.action_log import ACTION_LOG_21_COLUMNS,evaluate_pending_action_logs,export_action_logs_csv,record_ticket_execution
from ad_growth.budget_constitution import derive_t6_channels_from_meta_ads,parse_t6_pacing_csv,run_t6_dual_track_monitor
from ad_growth.storage import AdGrowthStore

def mk(db): return AdGrowthStore(str(db))
def ad(id,spend,conv,rev): return SimpleNamespace(ad_id=id,channel='meta',campaign_role='scaling_80',days_running=1,spend_usd=spend,conversions=conv,revenue_usd=rev,lpv_rate_pct=40)

def test_batch_trend_actionlog_rollback_and_csv(tmp_path):
    st=mk(tmp_path/'x.duckdb')
    st.record_meta_batch_snapshot([ad('A',100,5,400)],{'filename':'a.csv'})
    st.record_meta_batch_snapshot([ad('A',100,4,440)],{'filename':'b.csv'})
    tr=st.compute_latest_batch_trend(); assert tr['has_previous'] and round(tr['delta_exec_roas'],1)==0.4
    log=record_ticket_execution(st,{'ad_id':'A','sku_code':'M5','channel':'meta','action_detail':'test','baseline_spend_usd':100,'baseline_cpa_usd':40,'baseline_roas':4.5},'tester')
    res=evaluate_pending_action_logs(st,[ad('A',156,3,499.2)])
    assert res and res[0]['review_status']=='ROLLBACK_REQUIRED'
    txt=export_action_logs_csv(st.list_action_logs()); assert txt.startswith('\ufeff') and txt.splitlines()[0].lstrip('\ufeff').split(',')==ACTION_LOG_21_COLUMNS

def test_t6_real_csv_and_derived_fallback():
    rows=parse_t6_pacing_csv(Path('data/sample_t6_pacing_real.csv').read_bytes(),'sample.csv'); assert len(rows)==4
    r=run_t6_dual_track_monitor(rows); assert r['p0_alerts']>=2
    derived=derive_t6_channels_from_meta_ads([ad('A',100,5,400)]); assert derived and derived[0]['time_split_measured'] is False

def test_mcp_v41_tools():
    from mcp_server import get_meta_batch_trends,list_action_logs_and_rollbacks,record_executed_ticket_action
    assert json.loads(get_meta_batch_trends())['trend'] is not None
    row=json.loads(record_executed_ticket_action('X','M5','meta','P1','detail',40,4.0)); assert row['review_status']=='PENDING_REVIEW'
    assert 'rollback_required_count' in json.loads(list_action_logs_and_rollbacks(evaluate_now=False))

def test_v41_frontend_contract():
    html=Path('static/index.html').read_text(); js=Path('static/v4.js').read_text(); css=Path('static/warroom.css').read_text(); wjs=Path('static/warroom.js').read_text()
    assert html.count('<button class="nav-link')==5 and 'cmdk-overlay' in html and 'sub-02-actionlog' in html
    assert '/api/v4/action-logs' in js and '/api/v4/t6-upload-csv' in js
    assert 'linear-gradient' not in css and 'radial-gradient' not in css and 'openCmdK' in wjs
