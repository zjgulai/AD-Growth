import csv, datetime as dt, io, uuid
from typing import Any
ACTION_LOG_21_COLUMNS=['log_id','created_at','operator','market','channel','sku_code','ad_id','campaign_role','priority','automation_level','anomaly','root_cause_layer','action_type','action_detail','baseline_spend_usd','baseline_cpa_usd','baseline_roas','review_status','review_checked_at','post_cpa_usd','rollback_reason']
def record_ticket_execution(store,payload,operator_name):
    row={c:payload.get(c,'') for c in ACTION_LOG_21_COLUMNS}; now=dt.datetime.now().isoformat(timespec='seconds')
    row.update({'log_id':'LOG-'+uuid.uuid4().hex[:12],'created_at':now,'operator':operator_name,'market':payload.get('market','NA'),'review_status':'PENDING_REVIEW','review_checked_at':'','post_cpa_usd':None,'rollback_reason':''})
    for k in ('baseline_spend_usd','baseline_cpa_usd','baseline_roas'): row[k]=float(payload.get(k) or 0)
    return store.insert_action_log(row)
def _metrics(ad):
    conv=float(getattr(ad,'conversions',0) or 0); spend=float(getattr(ad,'spend_usd',0) or 0); rev=float(getattr(ad,'revenue_usd',0) or 0)
    return spend,(spend/max(1e-9,conv) if conv else 0.0),(rev/max(1e-9,spend) if spend else 0.0)
def evaluate_pending_action_logs(store,current_ads):
    ads={str(a.ad_id):a for a in (current_ads or [])}; out=[]
    for log in store.list_action_logs('PENDING_REVIEW',500):
        ad=ads.get(str(log['ad_id']))
        if not ad: continue
        spend,cpa,roas=_metrics(ad); base_c=float(log['baseline_cpa_usd'] or 0); base_r=float(log['baseline_roas'] or 0); base_s=float(log['baseline_spend_usd'] or 0)
        if spend<=base_s and int(getattr(ad,'conversions',0) or 0)==0: continue
        if not base_c or not base_r: continue
        dc=(cpa-base_c)/base_c*100; dr=(roas-base_r)/base_r*100
        if dc>=20 or dr<=-20:
            st='ROLLBACK_REQUIRED'; reason=f'CPA变化{dc:+.1f}%，ROAS变化{dr:+.1f}%；触发G8自动回滚：建议砍预算20–30%稳2周。'
        else: st='PASSED'; reason=f'CPA变化{dc:+.1f}%，ROAS变化{dr:+.1f}%，未触发回滚。'
        now=dt.datetime.now().isoformat(timespec='seconds'); store.update_action_log_review(log['log_id'],st,now,round(cpa,2),reason)
        out.append({'log_id':log['log_id'],'review_status':st,'cpa_change_pct':round(dc,1),'roas_change_pct':round(dr,1),'rollback_reason':reason})
    return out
def export_action_logs_csv(logs):
    buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=ACTION_LOG_21_COLUMNS); w.writeheader(); w.writerows([{c:x.get(c,'') for c in ACTION_LOG_21_COLUMNS} for x in logs]); return '\ufeff'+buf.getvalue()
