"""Deterministic review of every catalogue row; proposals only, no provider calls."""
import collections,datetime,json
from ooo_composition_review import funding_assessment
def saleable_stock(row):
 # Either confirmed WB warehouse stock or seller stock can serve advertising.
 # Procurement inventory is a replenishment signal, not a second serving-stock gate.
 stock=row.get('stock_wb')or{}
 return any(isinstance(stock.get(k),(int,float))and stock[k]>0 for k in ('wb','mp'))

def clearly_negative_economics(row,day):
 observed=row.get('cohort_observed_at','')or''
 age=(datetime.date.fromisoformat(day)-datetime.date.fromisoformat(observed[:10])).days if observed else None
 upper=row.get('model_upper_before_ads_rub');closed=(row.get('cohort')or{}).get('closed',0)
 return age is not None and 0<=age<=14 and closed>=10 and isinstance(upper,(int,float))and upper<0

def minimum_bid_exclusions(a,e,day):
 """Proposals only: sustained failure at the minimum, after the latest known change.

 Never infer a placement from blended traffic. An exclusion covers the whole SKU.
 Require seven complete returned campaign days, 90 clicks/300 KGS and three
 recent spending days without direct orders. This is not an automatic WB stop.
 """
 end=datetime.date.fromisoformat(day)-datetime.timedelta(days=1)
 earliest=end-datetime.timedelta(days=13);last3={str(end-datetime.timedelta(days=i))for i in range(3)}
 stats=e['sources']['advertising14']['data'];result=[];checks=[]
 for r in a['rows']:
  for m in r['members']:
   if m['status']not in(9,11):continue
   cfg=a['configurations'][str(m['cid'])]
   placements=[p for p,on in m['placements'].items()if on]
   if not placements or any(m['bids'].get(p)!=(270 if m['cid']==39605579 and p=='recommendations'else 325)for p in placements):continue
   member_change=a.get('composition_context',{}).get(str(m['cid']),{}).get('member_changed_at',{}).get(str(r['nm']))
   dates=[member_change[:10]]if member_change else[v[:10]for v in cfg.get('timestamps',{}).values()if isinstance(v,str)and v[:10]<='2099-12-31']
   dates += [v['at'][:10]for v in a.get('verified_bid_changes',[])if v['cid']==m['cid']and v['nm']==r['nm']]
   if not dates:continue
   start=max(earliest,datetime.date.fromisoformat(max(dates))+datetime.timedelta(days=1))
   if start>end:continue # Change day is mixed; at least one FULL day required.
   short_test=(end-start).days<6
   campaign=next((c for c in stats if c['advertId']==m['cid']),{})
   observed={d['date'][:10]for d in campaign.get('days',[])}
   required={str(start+datetime.timedelta(days=i))for i in range((end-start).days+1)}
   if not required<=observed:continue
   totals=collections.Counter();recent={d:collections.Counter()for d in last3};spending_days=set()
   for c in stats:
    for d in c.get('days',[]):
     dt=d['date'][:10]
     if dt not in required:continue
     for app in d.get('apps',[]):
      for n in app.get('nms',[]):
       if n['nmId']!=r['nm']:continue
       values={k:n.get(k,0)for k in ('sum','sum_price','orders','clicks')}
       if values['sum']>0:spending_days.add(dt)
       totals.update(values)
       if dt in recent:recent[dt].update(values)
   drr=totals['sum']/totals['sum_price']*100 if totals['sum_price']>0 else None
   sustained=len(spending_days)>=3 and all(v['orders']==0 for v in recent.values())and any(v['sum']>0 for v in recent.values())
   ready=totals['sum']>=300 and totals['clicks']>=90 and sustained and(drr is None or drr>5)
   if short_test:
    native=a.get('campaigns',{}).get(str(m['cid']),{})
    def high(p):return p.get('sum',0)>0 and(p.get('sum_price',0)<=0 or p['sum']/p['sum_price']*100>5)
    # A costly new test must not wait a week: the mixed launch day is excluded,
    # both native campaign periods are above target, and 100 FULL-day clicks
    # with >=300 KGS have produced no direct SKU orders. Proposals only.
    ready=totals['sum']>=300 and totals['clicks']>=100 and totals['orders']==0 and high(native.get('day',{}))and high(native.get('three',{}))
   checks.append({'cid':m['cid'],'nm':r['nm'],'period':[str(start),str(end)],'all_campaign_totals':dict(totals),'drr':drr,'short_costly_test':short_test,'propose_exclusion':ready})
   if ready:result.append({'kind':'exclude_sku','cid':m['cid'],'nm':r['nm'],'article':r['article']})
 return result,checks

def executable_campaign_actions(actions,configurations):
 """Propose an explicit pause instead of removing the last campaign member.

 Already paused campaigns need no status action. Members are retained.
 This normalizes proposals only and never performs a WB write.
 """
 result=list(actions);checks=[]
 for cid in sorted({x['cid']for x in actions}):
  cfg=configurations.get(str(cid))
  if cfg is None:raise ValueError('Action campaign configuration missing')
  members={x['nm_id']for x in cfg.get('nm_settings',[])}
  cuts={x['nm']for x in actions if x['cid']==cid and x['kind']=='exclude_sku'}
  adds={x['nm']for x in actions if x['cid']==cid and x['kind']=='add_sku'}
  if members and not(members-cuts|adds):
   result=[x for x in result if x['cid']!=cid]
   if cfg['status']==9:result.append({'kind':'pause_campaign','cid':cid})
   elif cfg['status']!=11:raise ValueError('Unsupported whole-campaign proposal status')
   checks.append({'cid':cid,'retained_members':sorted(members),'replaced_exclusions':sorted(cuts),'proposal':'pause_campaign'if cfg['status']==9 else'already_paused_noop','requires_separate_approval':cfg['status']==9,'wb_writes':0})
 return result,checks

def evaluate_funding(cid,cfg,campaign,balance,rows,missing_days):
 """Evaluate active AND paused campaigns; return proposals, never resume permissions."""
 members=[r for r in rows if any(m['cid']==int(cid)for m in r['members'])]
 stocked=[r for r in members if saleable_stock(r)]
 positive=[r for r in stocked if(r.get('model_lower_before_ads_rub')or 0)>0]
 last=campaign.get('day',{});three=campaign.get('three',{})
 drr=lambda x:x.get('sum',0)/x['sum_price']*100 if x.get('sum_price',0)>0 else None
 result={'cid':int(cid),'campaign_status':cfg.get('status'),'balance_kgs':balance,'decision':'not_needed','amount_kgs':None,'day_drr':drr(last),'three_drr':drr(three),'stocked_skus':len(stocked),'positive_scenario_skus':len(positive),'resume_authorized':False}
 def stop(reason):result['decision']=reason;return result
 if int(cid)in(41517533,39605582):return stop('owner_hold')
 if cfg.get('status')not in(9,11):return stop('ineligible_campaign_status')
 if missing_days:return stop('incomplete_recent_days')
 if not isinstance(balance,(int,float)):return stop('unknown_budget')
 if not positive:return stop('economics_or_stock_unconfirmed')
 # Paused campaigns need actual recent traffic, not late attribution alone.
 if cfg['status']==11:
  if three.get('clicks',0)<30 or three.get('sum',0)<100:return stop('paused_recent_delivery_insufficient')
  if last.get('sum',0)<=0:return stop('paused_no_recent_spend_late_attribution_not_restart_evidence')
  if len(positive)!=len(stocked):return stop('paused_composition_economics_review_required')
 if drr(last)is None or drr(three)is None:return stop('drr_undefined')
 if max(drr(last),drr(three))>5:return stop('drr_above_target')
 if last.get('sum',0)<=balance:return stop('budget_sufficient')
 gap=last['sum']-balance
 result.update(decision='propose_topup',amount_kgs=1200 if gap<=1200 else int((gap+99)//100*100))
 return result

def review(a,e,day):
 yesterday=(datetime.date.fromisoformat(day)-datetime.timedelta(days=1)).isoformat()
 period=[(datetime.date.fromisoformat(day)-datetime.timedelta(days=i)).isoformat()for i in (3,2,1)]
 dates={str(c['advertId']):{d['date'][:10]for d in c['days']}for c in e['sources']['advertising14']['data']}
 missing={cid:[d for d in period if d>=cfg.get('timestamps',{}).get('created','')[:10] and d not in dates.get(cid,set())]for cid,cfg in a['configurations'].items()};missing={k:v for k,v in missing.items()if v}
 actions=[];checks=[];funding=[];funding_checks=[]
 for r in a['rows']:
  own=(r['funnel14']or{}).get('statistic',{}).get('selected',{})
  negative_economics=clearly_negative_economics(r,day)
  p=collections.Counter()
  for m in r['members']:p.update((m['ads']or{}).get('three',{}))
  knownstock=saleable_stock(r)
  checks.append({'nm':r['nm'],'article':r['article'],'all_members_three':dict(p),'own_orders':own.get('orderCount'),'buyouts':own.get('buyoutCount'),'cancels':own.get('cancelCount'),'stock_wb':r['stock_wb'],'stock_msk':r['free_msk'],'mature_cohort':r['cohort'],'scenario_lower_before_ads_rub':r['model_lower_before_ads_rub'],'overlapping_campaigns':[m['cid']for m in r['members']],'growth_review':'Sparse direct attribution or mixed placement cannot establish a ready raise/add; stock and mature before-ad scenario checked, no profit assertion.'})
  for m in r['members']:
   if negative_economics and m['status']in(9,11)and m['cid']not in(41517533,39605582):
    actions.append({'kind':'exclude_sku','cid':m['cid'],'nm':r['nm'],'article':r['article']});continue
   if m['status']!=9 or m['cid']in(41517533,39605582)or not knownstock:continue
   # Only a single serving placement gives an unambiguous bid target.
   placements=[k for k,v in m['placements'].items()if v]
   if len(placements)!=1:continue
   placement=placements[0];bid=m['bids'].get(placement);minimum=270 if m['cid']==39605579 and placement=='recommendations'else 325
   v=(m['ads']or{}).get('three',{});last=(m['ads']or{}).get('day',{})
   if type(bid)is int and bid>minimum and v.get('clicks',0)>=30 and v.get('sum',0)>=100 and v.get('orders',0)==0 and last.get('orders',0)==0 and last.get('sum',0)>0:
    actions.append({'kind':'reduce_bid','cid':m['cid'],'nm':r['nm'],'article':r['article'],'placement':placement,'from_minor':bid,'to_minor':minimum})
 exclusions,minimum_checks=minimum_bid_exclusions(a,e,day)
 actions.extend(exclusions)
 actions=list({(v['cid'],v.get('nm'),v['kind'],v.get('placement')):v for v in actions}.values())
 actions,campaign_action_checks=executable_campaign_actions(actions,a['configurations'])
 no_funding={x['cid']for x in campaign_action_checks}
 for cid,cfg in a['configurations'].items():
  if int(cid)in no_funding:
   funding_checks.append({'cid':int(cid),'decision':'whole_campaign_paused_or_proposed_pause_no_funding','resume_authorized':False,'campaign_action_check':next(x for x in campaign_action_checks if x['cid']==int(cid))});continue
  check=funding_assessment(evaluate_funding,cid,cfg,a['campaigns'].get(cid,{}),a['budgets'].get(cid),a['rows'],missing.get(cid,[]),e,day,a.get('composition_context',{}).get(str(cid),{}))
  funding_checks.append(check)
  if check['decision']=='propose_topup':funding.append({'cid':int(cid),'amount_kgs':check['amount_kgs']})
 assert len(checks)==len(a['rows'])
 # Keep rationale outside PNG; an empty reduction list is not a minimum-bid review.
 for check in minimum_checks:
  next(r for r in checks if r['nm']==check['nm']).setdefault('minimum_bid_review',[]).append(check)
 return {'status':'reviewed_proposals_only','actions':actions,'funding':funding,'budgets':a['budgets'],'internal_analysis':{'catalogue':351,'sku_checks':checks,'funding_checks':funding_checks,'missing_required_day':missing,'sources_at':a['sources_at'],'historical_coverage':e.get('advertising_coverage'),'rules':'No zero fill. DRR native campaign first; no averages. No automatic pause/exclusion from no orders. Bid reductions only unambiguous serving placement above cached minimum. No raise/add without robust placement evidence. Active and paused campaigns both evaluated with recorded reasons; paused proposals require recent delivery and composition economics review, never authorize resume. Funding only actual one-day cash shortfall with native day/3d DRR<=5 and positive dated RUB-before-ad stock scenario; minimum1200 not authorization. No actual profit or FX conversion claimed. Recent minimum-bid changes never reissued.','economics':'RUB scenario before advertising only, mature cohort date explicit, no confirmed KGS/RUB FX or actual profit claim. Associated orders not proof of direct SKU efficacy.','wb_writes':0,'model_calls':0}}
