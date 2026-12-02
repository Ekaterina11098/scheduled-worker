"""Completed-day cost-containment proposals from dated own inputs; never executes writes."""
import copy,math
from datetime import datetime,timezone,timedelta

def finite(v):return type(v) in (int,float) and math.isfinite(v)

def model_rows(inputs,policy,delivery):
 from china_expected_order_profit import buyout_from_product
 own={int(r['nm_id']):r for r in inputs['products']['rows']}
 prices={int(r['nm_id']):r for r in inputs['prices']['rows']}
 stocks={r['article'].casefold():r for r in inputs['stock']['rows']}
 fx=float(inputs['fx']['rub_per_cny']);out={};missing={}
 if not finite(fx) or fx<=0:raise ValueError('Verified FX missing')
 for nm,pr in prices.items():
  try:
   p=own.get(nm);planned=(policy.get('planned_buyout_by_nm')or{}).get(str(nm))
   if p is None and not planned:raise ValueError('Product buyout source missing')
   b=buyout_from_product(p)if p is not None else dict(source='fallback',sample_size=0,probability=None)
   if b['source']=='fallback'and planned:
    probability=planned.get('probability')
    if not finite(probability)or not 0<=probability<=1 or not planned.get('source_ref'):raise ValueError('Approved planned buyout invalid')
    b=dict(b,probability=probability)
   if b.get('probability')is None:raise ValueError('Product buyout source missing')
   q=float(b['probability']);st=stocks[pr['article'].casefold()]
   cost=st.get('cost_rub') if 'cost_rub' in st else st.get('price',0)/100
   currency='RUB' if 'cost_rub' in st else inputs['stock'].get('cost_currency','RUB')
   if currency not in ('CNY','RUB'):raise ValueError('Stock valuation currency invalid')
   cost_cny=cost if currency=='CNY' else cost/fx
   free=st.get('available') if 'available' in st else st['stock']-st['reserve']
   price=pr['seller_price']
   if finite(free) and free<=0:
    out[str(nm)]=dict(stock_free=free,stock_observed_at=inputs['stock']['observed_at'],price_observed_at=inputs['prices']['observed_at'],seller_price_cny=price,observed_at=inputs['products']['observed_at'],model_unavailable='No available MSK stock; missing valuation is not zero COGS')
    continue
   if not all(finite(v) for v in [cost,free,price]) or cost<=0 or price<=0:raise ValueError('Current cost, stock or price invalid')
   fee=(p or{}).get('total_commission_without_spp_in_sales');fee_fallback=not finite(fee) or not 0<fee<100
   if fee_fallback:fee=policy['commission_pct']
   log=policy.get('logistics_by_nm',{}).get(str(nm)) or delivery.get('rows',{}).get(pr['article'])
   if not log or not finite(log.get('delivery_cny')):raise ValueError('Logistics model missing')
   payment_reserve=policy.get('payment_reserve_pct',0)
   if not finite(payment_reserve)or not 0<=payment_reserve<100:raise ValueError('Payment reserve invalid')
   before=q*(price*(1-(fee+policy['tax_pct']+payment_reserve)/100)-cost_cny)-log['delivery_cny']-policy['handling_rub']/fx
   out[str(nm)]=dict(observed_at=inputs['products']['observed_at'],fx_date=inputs['fx'].get('effective_date'),fx_rub_per_cny=fx,fx_source=inputs['fx'].get('source'),own_cogs_rub=cost_cny*fx,own_cogs_cny=cost_cny,cost_source_currency=currency,seller_revenue_rub=price*fx,seller_price_cny=price,
    stock_free=free,stock_observed_at=inputs['stock']['observed_at'],price_observed_at=inputs['prices']['observed_at'],
    expected_margin_before_ads_cny=before,owner_strategy_review=True,buyout=q,sample_size=b['sample_size'],sample_reliable=b['sample_size']>=20,
    commission_pct=fee,tax_pct=policy['tax_pct'],payment_reserve_pct=payment_reserve,handling_rub=policy['handling_rub'],commission_policy_fallback=fee_fallback,buyout_fallback=b['source']=='fallback',logistics_cny=log['delivery_cny'],logistics_source=log.get('delivery_source'),logistics_historical=log.get('route')!='Moscow_FBS',planned_buyout_source=planned.get('source_ref')if planned and b['source']=='fallback'else None,
    period_from=inputs['products']['period_from'],period_to=inputs['products']['period_to'],source_ids=['own_buyout','seller_price_CNY','MSK_stock_reserve_COGS','CBR','historical_logistics'],
    unknown_reverse_and_shared_costs=True,preliminary=True)
  except (KeyError,ValueError,TypeError,ZeroDivisionError) as ex:missing[str(nm)]=str(ex)
 return dict(status='available',rows=out,missing=missing,observed_at=inputs['products']['observed_at'])

def apply(bundle,source,minima):
 """A high completed-day DRR at minimum CPC is reviewed now, not postponed indefinitely."""
 from china_completed_cost_scan import expand
 from china_advertising_decision_contract import normalize
 from china_advertising_target import target_pct
 target=target_pct(bundle,source)
 out=normalize(expand(bundle,source,minima),source);states={c['id']:c for b in source['batches'].values() for c in b['campaigns']['adverts']}
 economics=source.get('economics',{}).get('rows',{});clock=datetime.now(timezone.utc)
 def dated(at,hours):
  try:return 0<=(clock-datetime.fromisoformat(at.replace('Z','+00:00'))).total_seconds()<=hours*3600
  except (ValueError,TypeError,AttributeError):return False
 for c in out['campaigns']:
  state=states[c['id']]
  if c['status']not in(9,11) or c['payment']!='cpc':continue
  settings={r['nm_id']:r for r in state['nm_settings']}
  zone='search' if state['settings']['placements'].get('search') else 'recommendations'
  for r in c.get('focus',[]):
   if r['nm'] not in settings:
    r['action']=None;r['already_excluded']=True;continue
   if r.get('pending_first_day'):
    r['action']=None
    continue
   p=(r.get('comparison') or {}).get('after') or r['period'];spend=p['spend'];orders=p['orders'];amount=p['amount']
   candidate_model=economics.get(str(r['nm']),{})
   margin=candidate_model.get('expected_margin_before_ads_cny')
   risk=spend>0 and (orders==0 or amount<=0 or spend/amount>target/100 or finite(margin) and orders*margin<spend)
   existing=r.get('action')or{}
   cost_action=existing.get('kind')=='ad_exclude_sku' or (existing.get('kind')=='ad_set_bid' and existing.get('target_minor',0)<existing.get('old_minor',0))
   if not risk and not cost_action:continue
   e=economics.get(str(r['nm']),{});old=settings[r['nm']]['bids_kopecks'][zone];minimum=minima.get(str(c['id'])+':'+str(r['nm']))
   # FBS warehouse zero alone does not establish zero FBO or another selling route.
   # It does not require inventing a missing buyout/logistics model.
   inputs=source.get('full_growth_inputs')or{}
   published=inputs.get('published_stock')or{}
   amounts=published.get('amounts')or{}
   prices=inputs.get('prices')or{}
   exact_prices=[x for x in prices.get('rows',[])if x.get('nm_id')==r['nm']]
   if (published.get('availability_scope')=='all_sellable_routes' and str(r['nm'])in amounts and type(amounts[str(r['nm'])])in(int,float)
       and amounts[str(r['nm'])]==0 and str(r['nm'])not in published.get('missing_nm_ids',[])
       and dated(published.get('observed_at'),24) and dated(prices.get('observed_at'),24)
       and len(exact_prices)==1 and exact_prices[0].get('currency')=='CNY'
       and finite(exact_prices[0].get('seller_price')) and exact_prices[0]['seller_price']>0):
    r.pop('data_blocker',None)
    r.update(candidate_for_manual_review=False,economics=dict(published_stock=0,
      published_stock_observed_at=published['observed_at'],availability_only=True,
      financial_model_unavailable=not bool(e),not_proven_financial_loss=True))
    r['action']=dict(id=str(c['id'])+':'+str(r['nm']),kind='ad_exclude_sku',
      campaign_id=c['id'],nm_id=r['nm'],placement=zone,old_minor=old,article=r['article']) if len(settings)>1 and state.get('restrictions',{}).get('can_change_nms')is True else None
    r['decision']='Исключить из этой РК до восстановления опубликованного остатка WB.' if r['action'] else 'Не повышать ставку: опубликованный остаток WB отсутствует.'
    r['reason']='WB подтвердил опубликованный остаток 0; слабый спрос или убыток этим не доказаны.'
    continue
   r['current_bid_minor']=old;r['minimum_bid_minor']=minimum
   if e.get('availability_scope')=='all_sellable_routes' and finite(e.get('stock_free')) and e['stock_free']<=0 and dated(e.get('stock_observed_at'),24):
    r['candidate_for_manual_review']=False;r['economics']=copy.deepcopy(e)
    r['action']=dict(id=str(c['id'])+':'+str(r['nm']),kind='ad_exclude_sku',campaign_id=c['id'],nm_id=r['nm'],placement=zone,old_minor=old,article=r['article']) if len(state['nm_settings'])>1 and state.get('restrictions',{}).get('can_change_nms') is True else None
    r['decision']='Исключить из этой РК до возврата доступного остатка МСК.' if r['action'] else 'Не повышать ставку и не пополнять: доступный остаток МСК отсутствует.'
    r['reason']='Остаток МСК минус резерв '+str(e['stock_free'])+'. Stockout не доказывает слабый спрос.'
    continue
   complete=e and dated(e.get('observed_at'),48) and dated(e.get('stock_observed_at'),24) and dated(e.get('price_observed_at',e.get('observed_at')),24)
   if not complete or not all(finite(e.get(k)) for k in ['expected_margin_before_ads_cny','stock_free','own_cogs_rub','seller_price_cny']) or type(minimum)is not int:
    r['action']=None;r['data_blocker']='Exact dated economics/price/stock/minimum unavailable'
    r['decision']=f'Не повышать {old/100:g} ¥ и не пополнять до восстановления точных данных.'
    continue
   r['economics']=copy.deepcopy(e);r['candidate_for_manual_review']=False
   model_before=e['expected_margin_before_ads_cny'];r['model_profit_for_attributed_orders_cny']=orders*model_before-spend
   drr=100*spend/amount if amount>0 else None
   facts=f'{spend:.2f} ¥; {int(p["clicks"])} кликов; {int(orders)} прямых заказов; '+(f'ДРР {drr:.2f}%.' if drr is not None else 'ДРР не определена.')
   r['reason']=facts+' Экономика предварительная; ассоциированные заказы и неизвестные общие расходы не распределены.'
   if e.get('buyout_fallback'):r['reason']+=f" Нет завершённой собственной выборки: выкуп{e['buyout']*100:g}% — допущение, не факт."
   base=dict(id=str(c['id'])+':'+str(r['nm']),campaign_id=c['id'],nm_id=r['nm'],placement=zone,old_minor=old,article=r['article'])
   # Ordered traffic with an unreliable buyout cohort is not proof of a loss.
   # Keep uncertain tests; do not turn a fallback/immature cohort into exclusion.
   if orders>0 and e.get('sample_reliable') is not True:
    r['action']=None;r['candidate_for_manual_review']=True
    r['decision']=f'Сохранить {old/100:g} ¥ без усиления: выкупная выборка недостаточна.'
    r['reason']+=' Модельный минус при ненадёжной выборке не подтверждает убыток; снижение или исключение не готово.'
    r['held_unreliable_ordered_economics']=True
    continue
   own_model=e.get('sample_size',0)>=5 and not e.get('buyout_fallback') and not e.get('commission_policy_fallback')
   decision_days=(r.get('decision_window')or{}).get('days',(r.get('comparison')or{}).get('to_days')or out.get('days',[]))
   last_day=(out.get('days')or[None])[-1]
   raw=next((z for batch in source['batches'].values()for z in batch.get('stats',[])if z['advertId']==c['id']),{})
   latest_rows=[n for d in raw.get('days',[])if d['date'][:10]==last_day and last_day in decision_days for app in d.get('apps',[])for n in app.get('nms',[])if n['nmId']==r['nm']]
   latest={k:sum(n.get(f,0)for n in latest_rows)for k,f in [('spend','sum'),('orders','orders'),('amount','sum_price'),('clicks','clicks')]}
   latest_zero_loss=own_model and latest['orders']==0 and latest['clicks']>=100 and latest['spend']>=max(model_before,e['seller_price_cny']*.05)
   zero_order_overrun=own_model and len(decision_days)>=2 and orders==0 and p['clicks']>=100 and spend>=e['seller_price_cny']*.05
   latest_drr=100*latest['spend']/latest['amount']if latest['amount']>0 else None
   deterioration=own_model and old>minimum and latest['clicks']>=100 and latest_drr is not None and drr is not None and latest_drr>max(target,drr*1.2)
   if latest_zero_loss or zero_order_overrun or deterioration:
    r['completed_cost_guard']=dict(latest_day=last_day,latest=latest,zero_order_overrun=zero_order_overrun,latest_zero_loss=latest_zero_loss,deterioration=deterioration)
    r['reason']+=' Последний завершённый день: '+f"{latest['spend']:.2f} ¥; {int(latest['clicks'])} кликов; {int(latest['orders'])} прямых заказов."
   meaningful=(p['clicks']>=100 or own_model and model_before<=0 and p['clicks']>=30) and spend>=max(0,model_before,e['seller_price_cny']*.05)
   # A reliable negative unit model cannot be repaired by buying more clicks.
   # This still requires completed post-change traffic and fresh own inputs above.
   negative_own_unit=own_model and e.get('sample_reliable')is True and e.get('sample_size',0)>=20 and model_before<=0 and spend>0
   meaningful=meaningful or negative_own_unit
   bounded_loss=orders==0 and p['clicks']>=30 and own_model and model_before>0 and spend>=max(model_before,e['seller_price_cny']*.05)
   # Reduce an expensive bid after three complete days of zero direct orders.
   # A whole order's high margin is not a licence to keep buying dearer clicks.
   closed_zero_cut=(old>minimum and own_model and orders==0 and
                    len(set(decision_days))>=3 and p['clicks']>=30 and
                    spend>=e['seller_price_cny']*.05)
   cumulative=completed_zero_exposure(source,state,r['nm'],out.get('day'))
   cumulative_loss=(old==minimum and cumulative and cumulative['orders']==0 and
                    cumulative['completed_days']>=3 and cumulative['clicks']>=30 and
                    cumulative['spend']>=max(model_before,e['seller_price_cny']*.05))
   if closed_zero_cut or cumulative_loss:
    r['completed_exposure_guard']=dict(three_day_cut=closed_zero_cut,cumulative=cumulative,
      preliminary=True,not_proven_financial_loss=True)
    r['reason']+=' Ограничение расхода без прямых заказов; малая выкупная выборка не доказывает убыток.'
    bounded_loss=True
   # Approved planned-buyout tests still need a finite completed-day loss review.
   # This is cost containment, never proof of actual buyout/profit or permission to fund.
   planned_test=(e.get('buyout_fallback')is True and e.get('sample_size')==0
                 and bool(e.get('planned_buyout_source')) and finite(e.get('buyout'))
                 and 0<e['buyout']<=1 and model_before>0)
   planned_overrun=planned_test and orders==0 and p['clicks']>=30 and spend>=min(model_before,e['seller_price_cny']*.05)
   if planned_overrun:
    bounded_loss=True
    r['completed_planned_test_guard']=dict(working_spend_cny=min(model_before,e['seller_price_cny']*.05),decision_days=decision_days,actual_buyout_proven=False)
   economic_overrun=(own_model or planned_test) and orders>0 and p['clicks']>=30 and r['model_profit_for_attributed_orders_cny']<0 and spend>=max(orders*max(0,model_before),e['seller_price_cny']*.05)
   if economic_overrun:
    bounded_loss=True
    r['completed_economic_overrun']=dict(decision_days=decision_days,modeled_after_ads_cny=r['model_profit_for_attributed_orders_cny'],preliminary=True)
   positive_own_model=(orders>0 and r['model_profit_for_attributed_orders_cny']>0 and not e.get('buyout_fallback') and not e.get('commission_policy_fallback') and e.get('sample_size',0)>=5)
   if positive_own_model and not(latest_zero_loss or deterioration or cumulative_loss):
    # A target DRR is not a break-even threshold; preserve uncertainty and a finite review.
    r['action']=None
    r['decision']=f'Сохранить {old/100:g} ¥ до оценки следующего полного дня: предварительная экономика положительна.'
    r['reason']+=' Расчёт не доказывает закрытую прибыль; превышение цели ДРР само по себе не основание для снижения или исключения.'
   elif old>minimum and (meaningful or bounded_loss or deterioration or latest_zero_loss or zero_order_overrun):
    r['action']=dict(base,kind='ad_set_bid',target_minor=minimum)
    r['decision']=f'Снизить {old/100:g} → {minimum/100:g} ¥ (минимум WB).'
   elif old==minimum and orders>0 and drr is not None and target<drr<=target*1.2 and r['model_profit_for_attributed_orders_cny']>0:
    r['action']=None
    limit=round(min(model_before,e['seller_price_cny']*.05),2)
    r['test_proposal']=dict(days=1,max_additional_spend_cny=limit,requires_separate_approval=True,execution_authorized=False)
    r['decision']=f'Оставить минимум {old/100:g} ¥ только как отдельно согласованный тест на 1 полный день; лимит допрасхода {limit:g} ¥; без пополнения.'
    r['reason']+=' Цель '+format(target,'g')+'% превышена незначительно; это предложение исключения из лимита на один день, не разрешение продолжать автоматически.'
   elif old==minimum and (meaningful or bounded_loss or latest_zero_loss or zero_order_overrun) and len(state['nm_settings'])>1 and state.get('restrictions',{}).get('can_change_nms') is True:
    r['action']=dict(base,kind='ad_exclude_sku');r['decision']='Исключить из этой РК: ставка уже на минимуме WB.'
   elif old==minimum and (meaningful or bounded_loss or latest_zero_loss or zero_order_overrun) and len(state['nm_settings'])==1:
    r['action']=dict(id='pause:'+str(c['id']),kind='pause_campaign',campaign_id=c['id'],status_before=9,nm_ids=sorted(settings))
    r['decision']='Приостановить РК: единственный товар исчерпал допустимый расход на минимуме WB.'
    c['financial_action']=copy.deepcopy(r['action']);c['financial_recommendation']=r['decision']
    c['budget_action']=None;c['budget_recommendation']='Не пополнять. Решение по РК — в рекламном PNG.'
   else:
    r['action']=None
    r['decision']=f'Сохранить {old/100:g} ¥: малая выборка; повторная оценка после следующего полного дня.'
    r['reason']+=' База для снижения/исключения пока мала; это не разрешение бессрочного теста или пополнения.'
   if r.get('action')and (closed_zero_cut or cumulative_loss):
    basis=cumulative if cumulative_loss else dict(coverage_from=decision_days[0],days=decision_days,spend=spend,clicks=p['clicks'])
    r['decision']+=f" За {basis['coverage_from']}–{basis['days'][-1]}: {basis['spend']:.2f} ¥, {int(basis['clicks'])} кликов, 0 прямых заказов."
   if c['status']==11 and r.get('action'):
    a=r['action']
    # A paused campaign may only receive a separately confirmed cheaper bid.
    # No implicit resume/funding, and no pointless repeated pause/exclusion.
    if a.get('kind')=='ad_set_bid' and a['target_minor']<old:
     a.update(status_before=11,paused_reduction_only=True)
     r['decision']+=' РК оставить на паузе, без пополнения.'
    else:r['action']=None
  c['attention']=[r for r in c.get('focus',[]) if r.get('action')]
 out['economic_review_complete']=not any(r.get('data_blocker') for c in out['campaigns'] for r in c.get('focus',[]))
 out['economic_review_blockers']=[dict(campaign_id=c['id'],article=r['article'],blocker=r['data_blocker']) for c in out['campaigns'] for r in c.get('focus',[]) if r.get('data_blocker')]
 return out

def completed_zero_exposure(source,state,nm,report_day):
 """Keep completed cost since the last actual SKU change; rolling windows cannot erase it."""
 if not report_day:return None
 from china_advertising_v2 import history
 from zoneinfo import ZoneInfo
 def local(at):return datetime.fromisoformat(at.replace('Z','+00:00')).astimezone(ZoneInfo('Europe/Moscow')).date().isoformat()
 from china_advertising_decision_contract import changed_day
 changed=changed_day(source,state,nm)
 raw=next((r for b in source['batches'].values() for r in b.get('stats',[]) if r['advertId']==state['id']),{})
 days=[d for d in raw.get('days',[]) if changed<d['date'][:10]<report_day]
 stored=source.get('completed_cost_ledger',{}).get(str(state['id']),{}).get(str(nm),{})
 # Retain dated known costs across an epoch correction, never the invalid older prefix.
 if stored.get('epoch')!=changed:
  stored=dict(days={d:v for d,v in stored.get('days',{}).items()if changed<d<report_day},older=stored.get('older',{})if stored.get('older',{}).get('first','')>changed else {})
 totals={d:dict(v)for d,v in stored.get('days',{}).items()if changed<d<report_day}
 older=stored.get('older',{})
 for d in days:
  rows=[n for a in d.get('apps',[])for n in a.get('nms',[])if n['nmId']==nm]
  totals[d['date'][:10]]=dict(spend=sum(n.get('sum',0)for n in rows),clicks=sum(n.get('clicks',0)for n in rows),orders=sum(n.get('orders',0)for n in rows))
 if not totals:return None
 return dict(days=sorted(totals),completed_days=len(totals)+older.get('day_count',0),
             **{k:sum(v[k]for v in totals.values())+older.get(k,0)for k in('spend','clicks','orders')},
             changed_day=changed,coverage_from=older.get('first',min(totals)))
