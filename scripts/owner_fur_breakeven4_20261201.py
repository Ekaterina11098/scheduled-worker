"""Exact owner-authorized four-item breakeven increase; all inputs private."""
from decimal import Decimal
import owner_price_rules_20261124 as engine
KEY='china_agent:owner_fur_breakeven4:20261201:v1'
def make_plan(rows,a):
    assert len(a['selections'])==4 and len({s['nmID'] for s in a['selections']})==4
    lookup={p['nmID']:p for p in rows};assert len(lookup)==len(rows)
    out=[]
    for s in a['selections']:
        p=lookup[s['nmID']]
        assert p['vendorCode']==s['article'] and p['currencyIsoCode4217']=='CNY' and p['editableSizePrice'] is False
        assert p['discount']==s['discount'] and p.get('clubDiscount')==0
        assert p.get('sizes') and all(Decimal(str(z['price']))==s['base'] and Decimal(str(z['discountedPrice']))==Decimal(s['current_cny']) for z in p['sizes']),'Current price changed'
        target=Decimal(s['target_cny']);factor=Decimal(100-s['discount'])/100;base=target/factor
        assert base==base.to_integral_value() and base>s['base'] and target>Decimal(s['current_cny'])
        out.append(dict(nmID=s['nmID'],article=s['article'],model=None,rate=1,missing_price=False,action='owner_exact_breakeven',old_base=s['base'],old_cny=s['current_cny'],target_cny=str(target),discount=s['discount'],club_discount=0,request=dict(nmID=s['nmID'],price=int(base),discount=s['discount']),status='ready'))
    return out
if __name__=='__main__':
    engine.KEY=KEY;engine.make_plan=make_plan;engine.main()
