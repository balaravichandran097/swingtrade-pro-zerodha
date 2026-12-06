import os, json, threading, time, io
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
import pandas as pd
import requests
from flask import Flask, redirect, request, jsonify, render_template_string, session
from kiteconnect import KiteConnect
from kiteconnect.exceptions import TokenException
from dotenv import load_dotenv
import secrets
from production import configure_production
load_dotenv(); app=Flask(__name__); tz=ZoneInfo('Asia/Kolkata')
key=os.getenv('KITE_API_KEY',''); secret=os.getenv('KITE_API_SECRET',''); kite=KiteConnect(api_key=key)
lock=threading.Lock(); state={'status':'Login required','running':False,'done':0,'total':0,'errors':0,'rows':[],'asof':None}
cache=Path('results.json')
if cache.exists():
 try: state.update(json.loads(cache.read_text())); state.update(status='Cached results — login required',running=False)
 except Exception: pass

def scan():
 if not lock.acquire(False): return
 state.update(running=True,status='Scanning',done=0,errors=0)
 try:
  kite.profile(); now=datetime.now(tz)
  end=now.date() if now.hour>=16 else now.date()-timedelta(days=1)
  if Path('universe.csv').exists(): u=pd.read_csv('universe.csv')
  else:
   r=requests.get('https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv',timeout=30,headers={'User-Agent':'Mozilla/5.0'}); r.raise_for_status(); u=pd.read_csv(io.StringIO(r.text))
  symbols=set(u['Symbol'].astype(str).str.strip()); instruments=[i for i in kite.instruments('NSE') if i['tradingsymbol'] in symbols and i['instrument_type']=='EQ']; state['total']=len(instruments); rows=[]; dates=[]
  for i in instruments:
   try:
    time.sleep(.4); d=pd.DataFrame(kite.historical_data(i['instrument_token'],end-timedelta(days=550),end,'day'))
    if len(d)<200: continue
    c=d.close; e20=c.ewm(span=20,adjust=False).mean(); e50=c.ewm(span=50,adjust=False).mean(); e200=c.ewm(span=200,adjust=False).mean(); delta=c.diff(); gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False).mean(); loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False).mean(); rsi=100-100/(1+gain.iloc[-1]/max(loss.iloc[-1],1e-9)); atr=pd.concat([d.high-d.low,(d.high-c.shift()).abs(),(d.low-c.shift()).abs()],axis=1).max(axis=1).ewm(alpha=1/14,adjust=False).mean().iloc[-1]; p=float(c.iloc[-1]); vol=float(d.volume.iloc[-1]/max(d.volume.iloc[-21:-1].mean(),1)); date=str(d.date.iloc[-1].date()); dates.append(date)
    trend=p>e20.iloc[-1]>e50.iloc[-1]>e200.iloc[-1]; breakout=p>d.high.iloc[-21:-1].max(); pullback=abs(p/e20.iloc[-1]-1)<.025; momentum=p/c.iloc[-6]-1>.03
    if not trend or not 50<=rsi<=75 or not (breakout or pullback or momentum) or atr<=0 or p<=2*atr: continue
    score=40+20*breakout+15*(vol>=1.5)+15*(55<=rsi<=68)+10*momentum
    rows.append(dict(symbol=i['tradingsymbol'],date=date,price=round(p,2),rsi=round(rsi,1),volume=round(vol,2),score=int(score),setup='Breakout' if breakout else 'Pullback' if pullback else 'Momentum',stop=round(p-2*atr,2),target=round(p+4*atr,2),target3=round(p+6*atr,2)))
   except TokenException: raise
   except Exception: state['errors']+=1
   finally: state['done']+=1
  if not dates: raise RuntimeError('No usable candles returned')
  latest=max(dates); state.update(rows=sorted([r for r in rows if r['date']==latest],key=lambda r:r['score'],reverse=True),asof=latest,status='Completed' if not state['errors'] else 'Partial scan — some requests failed'); cache.write_text(json.dumps({**state,'running':False}))
 except TokenException: state['status']='Session expired — login again'
 except Exception as e: state['status']='Scan failed: '+type(e).__name__
 finally: state['running']=False; lock.release()
@app.get('/login')
def login():
 if not key or not secret: return ('Configure Zerodha API credentials first', 503)
 session['kite_auth_nonce'] = secrets.token_urlsafe(24)
 return redirect(kite.login_url())
@app.get('/callback')
def callback():
 try:
  if not session.pop('kite_auth_nonce', None): return ('Open Connect Zerodha from this browser first.', 403)
  kite.set_access_token(kite.generate_session(request.args['request_token'],api_secret=secret)['access_token'])
  state['status']='Connected — ready to scan'
  return redirect('/')
 except Exception: return 'Login failed. Retry from terminal.',400
@app.post('/scan')
def start(): threading.Thread(target=scan,daemon=True).start(); return jsonify(ok=True)
@app.get('/status')
def status(): return jsonify(state)
@app.get('/')
def home():
 if 'csrf' not in session: session['csrf'] = secrets.token_urlsafe(32)
 return render_template_string(Path('index.html').read_text(), csrf_token=session['csrf'])
scheduler = configure_production(app, scan)
if __name__ == '__main__':
 app.run(host='0.0.0.0',port=int(os.environ.get('PORT',8000)),debug=False,use_reloader=False)
