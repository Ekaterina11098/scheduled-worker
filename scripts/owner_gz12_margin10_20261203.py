"""Apply only the owner's twelve exact margin10 seller prices; no messages."""
from decimal import Decimal
import owner_price_rules_20261124 as engine
KEY='china_agent:owner_gz12_margin10:20261203:v1'
def make_plan(rows,a):
 assert len(a['selections'])==12 and len({s['nmID'] for s in a['selections']})==12
 by={p['nmID']:p for p in rows};assert len(by)==len(rows)
 items=[]
 for s in a['selections']:
  p=by[s['nmID']]
  assert p['vendorCode']==s['article'] and p['currencyIsoCode4217']=='CNY' and p['editableSizePrice'] is False
  assert p['discount']==s['discount']==50 and p.get('clubDiscount')==0
  assert p.get('sizes') and all(Decimal(str(z['price']))==s['base'] and Decimal(str(z['discountedPrice']))==Decimal(str(s['current_cny'])) for z in p['sizes']),'Current price changed'
  target=Decimal(str(s['target_cny']));base=target*2
  assert base==base.to_integral_value() and 0<target<Decimal(str(s['current_cny']))
  items.append(dict(nmID=s['nmID'],article=s['article'],model=None,rate=1,missing_price=False,old_base=s['base'],old_cny=str(s['current_cny']),target_cny=str(target),discount=50,club_discount=0,request=dict(nmID=s['nmID'],price=int(base),discount=50),status='ready'))
 return items
if __name__=='__main__':
 engine.KEY=KEY;engine.make_plan=make_plan;engine.main()
