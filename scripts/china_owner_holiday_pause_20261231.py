"""One-time owner-authorized WB China holiday pause. No recurring worker side effects."""
import os, sys, datetime as dt, json, base64, time
from china_cloud_cost_control import Cache, WB, validate_identity, stamp, projection

TARGET=dt.datetime.fromisoformat('2026-12-30T21:01:00+00:00')
DEADLINE=TARGET+dt.timedelta(minutes=20)
KEY='china_agent:owner_holiday_pause:2026-12-31-0001:v1'
APPROVAL='Sentinel_64dfda12d0dc81918714aaa4078d7541'
REPO='Ekaterina11098/scheduled-worker'

def now(): return dt.datetime.now(dt.timezone.utc)
def inventory(w):
    raw=w.req('/adv/v1/promotion/count')
    groups=raw.get('adverts')
    if not isinstance(groups,list): raise RuntimeError('Incomplete promotion count')
    result={}
    for g in groups:
        rows=g.get('advert_list')
        if not isinstance(rows,list): raise RuntimeError('Missing campaign list')
        if 'count' in g and g['count']!=len(rows): raise RuntimeError('Count mismatch')
        for row in rows:
            cid=int(row['advertId'])
            if cid in result: raise RuntimeError('Duplicate campaign inventory')
            result[cid]=int(g['status'])
    return result

def detail(w,ids):
    output={}
    ids=sorted(ids)
    for i in range(0,len(ids),40):
        output.update(w.campaigns(ids[i:i+40]))
    if set(output)!=set(map(str,ids)): raise RuntimeError('Incomplete campaign detail')
    if any(v.get('currency')!='CNY' for v in output.values()): raise RuntimeError('Not China CNY')
    return output

def budgets(w,ids):
    output={}
    ids=sorted(ids)
    for i in range(0,len(ids),40):
        data=w.req('/api/advert/v2/budget','POST',dict(advertIds=ids[i:i+40]))
        for row in data.get('adverts',[]):
            if row.get('currency')!='CNY': raise RuntimeError('Budget currency mismatch')
            output[str(row['advertId'])]=row
    if set(output)!=set(map(str,ids)): raise RuntimeError('Incomplete budget read')
    return output

def snapshot(w):
    inv=inventory(w)
    active=sorted(k for k,v in inv.items() if v==9)
    # Live/paused/draft/current only; all historical statuses independently captured in count.
    live=sorted(k for k,v in inv.items() if v in (4,7,9,11))
    cs=detail(w,live) if live else {}
    if any(int(cs[str(k)]['status'])!=inv[k] for k in live): raise RuntimeError('Count and detail disagree')
    b_ids=sorted(k for k,v in inv.items() if v in (9,11))
    b=budgets(w,b_ids) if b_ids else {}
    return dict(observed_at=stamp(),inventory={str(k):v for k,v in inv.items()},active=active,config=cs,budgets=b)

def stable(c):
    p=projection(c)
    p.pop('status',None)
    return p

def main(mode):
    assert os.environ.get('GITHUB_REPOSITORY')==REPO and os.environ.get('GITHUB_RUN_ATTEMPT')=='1'
    c=Cache();w=WB()
    validate_identity(c,w)
    raw=w.token.split('.')[1]
    claims=json.loads(base64.urlsafe_b64decode(raw+'='*(-len(raw)%4)))
    exp_ok=claims.get('exp',0)>DEADLINE.timestamp()
    scope=int(claims.get('s',0))
    write_eligible=bool(scope & (1<<6)) and not bool(scope & (1<<30))
    token_type=claims.get('acc')
    rapid_eligible=token_type in (3,4)
    if mode=='preflight':
        if now()>=TARGET: raise RuntimeError('Preflight only before target')
        before=snapshot(w)
        result=dict(status='ready' if exp_ok and write_eligible and rapid_eligible else 'blocked',observed_at=stamp(),approval=APPROVAL,
                    target=TARGET.isoformat(),token_valid_through_target=exp_ok,advertising_write_scope=write_eligible,token_type=token_type,rapid_pause_rate_eligible=rapid_eligible,
                    inventory=before['inventory'],active=before['active'],budgets=before['budgets'],wb_writes=0,local_pc_required=False,workflow_run=os.environ.get('GITHUB_RUN_ID'))
        c.put(KEY+':preflight',result)
        print('Read-only preflight status:',result['status'],'active:',len(before['active']))
        return
    if mode!='execute': raise RuntimeError('Invalid mode')
    pre=c.get(KEY+':preflight') or {}
    if pre.get('status')!='ready' or pre.get('approval')!=APPROVAL or not exp_ok or not write_eligible or not rapid_eligible: raise RuntimeError('Verified preflight or authorization missing')
    if now()<TARGET-dt.timedelta(minutes=8) or now()>=DEADLINE: raise RuntimeError('Outside approved time window')
    # Prepare the connection before the precise boundary when possible. No mutating operation before TARGET.
    if now()<TARGET: time.sleep(max(0,(TARGET-now()).total_seconds()))
    if now()<TARGET or now()>=DEADLINE: raise RuntimeError('Not within execution time')
    validate_identity(c,w)
    before=snapshot(w)
    if not c.create(KEY+':started',dict(approval=APPROVAL,observed_at=stamp(),active=before['active'],workflow_run=os.environ.get('GITHUB_RUN_ID'))): raise RuntimeError('Execution already started; no duplicate')
    c.put(KEY+':before',before)
    items=[]
    for cid in before['active']:
        if now()>=DEADLINE:
            items.append(dict(id=cid,status='not_submitted_deadline'));continue
        one=dict(id=cid,request_at=stamp(),status='submitting',action='pause_only')
        if not c.create(KEY+':campaign:'+str(cid),one): raise RuntimeError('Duplicate campaign attempt')
        try:
            w.req('/adv/v0/pause?id='+str(cid),method='GET',write=True)
            one.update(status='accepted',receipt_at=stamp())
        except Exception as exc:
            one.update(status='uncertain',error_type=type(exc).__name__,receipt_at=stamp())
        c.put(KEY+':campaign:'+str(cid),one);items.append(one)
    after=None
    for i in range(3):
        try:
            after=snapshot(w)
            if all(after['inventory'].get(str(k))==11 for k in before['active']):break
        except Exception:
            pass
        if i<2:time.sleep(8)
    verification=[]
    if after:
        for cid in before['active']:
            k=str(cid)
            after_cfg=after['config'].get(k)
            same=bool(after_cfg and stable(before['config'][k])==stable(after_cfg))
            verification.append(dict(id=cid,status_before=9,status_after=after['inventory'].get(k),detail_status=after_cfg.get('status') if after_cfg else None,composition_bids_settings_same=same,budget_before=before['budgets'].get(k),budget_after=after['budgets'].get(k)))
        c.put(KEY+':after',after)
    done=bool(after is not None and not after['active'] and len(verification)==len(before['active']) and all(v['status_after']==11 and v['detail_status']==11 and v['composition_bids_settings_same'] for v in verification))
    result=dict(status='verified' if done else 'requires_reconciliation',approval=APPROVAL,observed_at=stamp(),started=before['observed_at'],items=items,verification=verification,all_statuses=after['inventory'] if after else None,still_active=after['active'] if after else None,wb_pause_attempts=sum(x['status']!='not_submitted_deadline' for x in items),other_wb_writes=0,no_auto_resume=True)
    c.put(KEY+':result',result)
    print('Holiday pause:',result['status'],'attempts:',result['wb_pause_attempts'])
if __name__=='__main__':main(sys.argv[1])
