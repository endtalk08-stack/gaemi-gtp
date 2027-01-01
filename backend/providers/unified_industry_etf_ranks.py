"""Independent strong/weak industry board, with KIS-only quotes and registered ETF holdings.

Never changes the existing broad sector map, HTS, orders or other quote feeds.
Only complete ETF rank coverage is published. Missing constituent rates remain missing.
"""
from __future__ import annotations
from datetime import datetime, timedelta, timezone, time as clock
from pathlib import Path
import json, math, os, tempfile, time
from backend.providers.broadcast_etf_ranks import auth, read, number, signed, kr_phase, KR_HOLIDAYS, KST, kr_daily_change
from backend.providers.broadcast_us_etf_ranks import us_phase, _read_stock
from backend.kis_broadcast_sector_etfs import _NY, _header_calendar, _header_close_time, _previous_header_day, _regular_header_close_row
from backend.us_news_shared import upload_json, read_r2_json

REGISTRY=Path(__file__).resolve().parents[1]/'data'/'industry_etf_rank_registry.json'
STATE=Path('/var/lib/gaemigtp-news/industry-etf-rank-state.json')
SOURCE='kis:industry-etf-registered-v1'
MEMBER_SELECTION='session-movers-v2'
KEY='private/broadcast-industry-ranks/{market}.json'
COUNTS={'us':36,'kr':33}
TTL={'us':300,'kr':120}

def load_registry(path=REGISTRY):
    data=json.loads(path.read_text())
    if data.get('schema_version')!=2:raise ValueError('registry_schema_mismatch')
    for market,count in COUNTS.items():
        rows=data['markets'][market]
        catalog=data['member_catalog'][market]
        if len(rows)!=count or len({r['code'] for r in rows})!=count or len({r['name'] for r in rows})!=count:
            raise ValueError('registry_count_mismatch')
        for r in rows:
            if not r['code'] or not r['name'] or not isinstance(r.get('members'),list) or len(r['members'])!=len(set(r['members'])) or len(r['members'])!=r['eligible_members'] or any(sym not in catalog for sym in r['members']):
                raise ValueError('bad_registry')
            r['members']=[catalog[sym] for sym in r['members']]
    return data

def kr_open_time(day):
    # KRX's official 2027 first trading-day notice (2026-12-17).
    return clock(10) if day.isoformat()=='2027-01-04' else clock(9)

def phase(market,now):
    if market=='us':return us_phase(now)
    local=now.astimezone(KST);d=local.date()
    if local.time()<kr_open_time(d) and d.weekday()<5 and d.isoformat() not in KR_HOLIDAYS:
        return 'close',prior_kr(d.isoformat())
    return kr_phase(now)

def kr_today_open(day,credentials,request=read):
    # Official KIS domestic holiday endpoint: never treat an exchange-closed
    # day as live merely because the calendar is a weekday.
    key=day.replace('-','');x=request('/uapi/domestic-stock/v1/quotations/chk-holiday','CTCA0903R',{'BASS_DT':key,'CTX_AREA_NK':'','CTX_AREA_FK':''},credentials)
    match=next((r for r in x.get('output',[]) if r.get('bass_dt')==key),None)
    if not match or match.get('opnd_yn') not in ('Y','N'):raise ValueError('kr_calendar_unverified')
    return match['opnd_yn']=='Y'

def prior_kr(day):
    d=datetime.fromisoformat(day).date()-timedelta(days=1)
    while d.weekday()>=5 or d.isoformat() in KR_HOLIDAYS:d-=timedelta(days=1)
    return d.isoformat()

def close_day(market,now):
    mode,day=phase(market,now)
    if mode=='close':return day
    if market=='us':return _previous_header_day(datetime.fromisoformat(day).date()).isoformat()
    return prior_kr(day)

def valid_until(market,mode,now):
    if mode=='live':return int((now+timedelta(seconds=TTL[market]*2)).timestamp()*1000)
    if market=='us':return int(_header_calendar(now)[2].timestamp()*1000)
    local=now.astimezone(KST);d=local.date()
    if local.time()>=kr_open_time(d) or d.weekday()>=5 or d.isoformat() in KR_HOLIDAYS:d+=timedelta(days=1)
    while d.weekday()>=5 or d.isoformat() in KR_HOLIDAYS:d+=timedelta(days=1)
    return int(datetime.combine(d,kr_open_time(d),KST).timestamp()*1000)

def kr_bulk(symbols,credentials,request=read):
    out={}
    for at in range(0,len(symbols),20):
        group=symbols[at:at+20];params={}
        for i,sym in enumerate(group,1):params.update({f'FID_COND_MRKT_DIV_CODE_{i}':'J',f'FID_INPUT_ISCD_{i}':sym})
        d=request('/uapi/domestic-stock/v1/quotations/intstock-multprice','FHKST11300006',params,credentials)
        for x in d.get('output',[]):
            sym=str(x.get('inter_shrn_iscd','')).strip();p=number(x.get('inter2_prpr'));b=number(x.get('inter2_prdy_clpr'));rate=signed(x.get('prdy_ctrt'),x.get('prdy_vrss_sign'))
            if sym not in group or p is None or b is None or min(p,b)<=0 or rate is None or abs((p/b-1)*100-rate)>.025:continue
            out[sym]=rate
    return out

def us_daily(row,day,credentials,request=read):
    s,ex=row['code'],row['exchange'];d=request('/uapi/overseas-price/v1/quotations/dailyprice','HHDFS76240000',{'AUTH':'','EXCD':ex,'SYMB':s,'GUBN':'0','BYMD':day.replace('-',''),'MODP':'0'},credentials)
    exact=_regular_header_close_row(s,ex,d,datetime.fromisoformat(day).date())
    if exact is None:raise ValueError('unverified_daily_bar:'+s)
    return exact['price'],exact['change_pct']

def us_live(row,baseline,credentials,request=read):
    s,ex=row['code'],row['exchange'];d=request('/uapi/overseas-price/v1/quotations/price','HHDFS00000300',{'AUTH':'','EXCD':ex,'SYMB':s},credentials)
    x=d.get('output') or {};p,base,reported=[number(x.get(k)) for k in ('last','base','rate')]
    if x.get('rsym')!='D'+ex+s or None in (p,base,reported) or min(p,base)<=0 or abs(base/baseline-1)>.001:raise ValueError('unverified_live_base:'+s)
    rate=(p/base-1)*100
    if abs(rate-reported)>.03:raise ValueError('unverified_live_rate:'+s)
    return rate

def selected_rank(rows, rates, member_rates):
    if set(rates)!={r['code'] for r in rows} or any(number(v) is None for v in rates.values()):raise ValueError('etf_price_coverage_incomplete')
    ranked=sorted(rows,key=lambda r:(-rates[r['code']],r['code']));count=len(ranked)
    # ETF performance ranks sectors; each sector's constituents rank by their own return.
    def pack(row,rank,descending):
        stocks=[]
        for h in row['members']:
            rate=member_rates.get(h['symbol'])
            if number(rate) is None:continue
            stocks.append({'symbol':h['symbol'],'name':h['name'],'change_pct':rate,**({'own_sector':h['sector']} if h.get('sector') else {}),**({'own_themes':[h['industry']]} if h.get('industry') else {})})
        valid=len(stocks)
        stocks=sorted((s for s in stocks if s['change_pct']>0),key=lambda s:(-s['change_pct'],s['symbol']))[:3] if descending else sorted((s for s in stocks if s['change_pct']<0),key=lambda s:(s['change_pct'],s['symbol']))[:3]
        return {'rank':rank,'code':row['code'],'name':row['name'],'market_name':row['etf_name']+' · ETF 등락률','change_pct':rates[row['code']],'stocks':stocks,'registered_count':len(row['members']),'member_valid_count':valid,'holdings_coverage':row.get('fund_holdings_coverage','unknown')}
    return [pack(r,i+1,True) for i,r in enumerate(ranked[:3])],[pack(r,count-i,False) for i,r in enumerate(reversed(ranked[-3:]))]

def build(market,now,registry,state,credentials,request=read,clock_now=lambda:datetime.now(timezone.utc)):
    rows=registry['markets'][market];mode,day=phase(market,now);reference=close_day(market,now);base_cache=state.setdefault('baselines',{}).setdefault(market,{})
    rates={}
    # The initial seed was previously verified from exact KIS daily bars. It
    # is usable only on that exact closed trading date (never for live rates).
    if market=='kr' and mode=='live':rates=kr_bulk([r['code'] for r in rows],credentials,request)
    else:
        for row in rows:
            s=row['code'];saved=row.get('close_seed',{})
            if market=='kr':
                rates[s]=saved['change_pct'] if saved.get('session_date')==day else kr_daily_change(s,day,credentials,request)
            else:
                if mode=='close':
                    if saved.get('session_date')==day:
                        p,rate=saved['price'],saved['change_pct']
                    else:p,rate=us_daily(row,day,credentials,request)
                    base_cache[s]=[day,p];rates[s]=rate
                else:
                    base=base_cache.get(s)
                    if not base or base[0]!=reference:
                        if saved.get('session_date')==reference:p=saved['price']
                        else:p,_=us_daily(row,reference,credentials,request)
                        base_cache[s]=[reference,p];base=base_cache[s]
                    rates[s]=us_live(row,float(base[1]),credentials,request)
    if set(rates)!={r['code'] for r in rows}:raise ValueError('etf_price_coverage_incomplete')
    ranked=sorted(rows,key=lambda r:(-rates[r['code']],r['code']))
    chosen=[r for r in ranked[:3] if rates[r['code']]>0]+[r for r in ranked[-3:] if rates[r['code']]<0]
    members={h['symbol']:h for r in chosen for h in r['members']};member_rates={}
    if market=='kr' and mode=='live':member_rates=kr_bulk(list(members),credentials,request)
    else:
        for sym,h in members.items():
            try:
                if market=='kr':rate=kr_daily_change(sym,day,credentials,request)
                else:rate=_read_stock({**h,'symbol':h.get('quote_symbol',sym)},mode,day,credentials,request,reference_day=reference)['change_pct']
                member_rates[sym]=rate
            except (OSError,ValueError,TypeError,RuntimeError,KeyError):continue
    strong,weak=selected_rank(rows,rates,member_rates)
    finished=clock_now()
    # Do not carry a snapshot across a market session transition.
    if phase(market,finished)!=(mode,day):raise ValueError('session_changed')
    return {'ok':True,'market':market,'source':SOURCE,'mode':mode,'session_date':day,'as_of':finished.isoformat(),'fetched_at':finished.isoformat(),'valid_until_ms':valid_until(market,mode,finished),'stale':False,'sector_count':len(rows),'valid_count':len(rows),'registry_as_of':registry['registry_as_of'],'member_selection':MEMBER_SELECTION,'items':strong,'weak_items':weak,'members_partial':any(len(r['stocks'])!=3 or r['member_valid_count']!=r['registered_count'] for r in strong+weak)}

def read_state():
    try:return json.loads(STATE.read_text())
    except (OSError,ValueError):return {}

def save_state(data):
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=STATE.parent,prefix='.industry-rank-',delete=False) as f:
        tmp=f.name;json.dump(data,f,ensure_ascii=False,separators=(',',':'))
    os.replace(tmp,STATE)

def main():
    registry=load_registry();state=read_state();snapshots=state.setdefault('snapshots',{});credentials=None
    for market in ('kr','us'):
        now=datetime.now(timezone.utc);mode,day=phase(market,now);previous=snapshots.get(market,{})
        if previous.get('member_selection')!=MEMBER_SELECTION:previous={}
        if not previous and mode=='close':
            # The first holiday snapshot was verified and published in advance.
            # Reuse it rather than pay for identical historical quotes twice.
            try:
                seed=read_r2_json(KEY.format(market=market))
                if seed.get('source')==SOURCE and seed.get('market')==market and seed.get('mode')=='close' and seed.get('session_date')==day and seed.get('valid_count')==COUNTS[market] and seed.get('member_selection')==MEMBER_SELECTION:
                    previous={'mode':mode,'session_date':day,'fetched_at':seed['fetched_at'],'member_selection':MEMBER_SELECTION};snapshots[market]=previous;save_state(state)
            except (OSError,ValueError,TypeError,KeyError,AttributeError):pass
        if previous.get('session_date')==day and previous.get('mode')==mode:
            if mode=='close':continue
            try:
                if (now-datetime.fromisoformat(previous['fetched_at'])).total_seconds()<TTL[market]:continue
            except (ValueError,KeyError,TypeError):pass
        # Wait for daily closing bars to settle. No after-hours price is used.
        local=now.astimezone(KST if market=='kr' else _NY)
        if mode=='close' and local.date().isoformat()==day:
            end=clock(15,30) if market=='kr' else _header_close_time(local.date())
            if local<datetime.combine(local.date(),end,local.tzinfo)+timedelta(minutes=15):continue
        try:
            credentials=credentials or auth()
            if market=='kr' and mode=='live':
                calendar=state.setdefault('kr_open_calendar',{})
                if day not in calendar:
                    calendar[day]=kr_today_open(day,credentials);save_state(state)
                if not calendar[day]:continue
            data=build(market,now,registry,state,credentials);upload_json(data,KEY.format(market=market));snapshots[market]={'mode':mode,'session_date':day,'fetched_at':data['fetched_at'],'member_selection':MEMBER_SELECTION};save_state(state)
            print('INDUSTRY_RANK_PUBLISHED',market,day,mode,data['valid_count'],[(r['code'],r['change_pct'],len(r['stocks'])) for r in data['items']+data['weak_items']],flush=True)
        except (OSError,ValueError,RuntimeError,TypeError,KeyError) as e:print('INDUSTRY_RANK_FAILED',market,type(e).__name__,str(e)[:130],flush=True)

if __name__=='__main__':main()
