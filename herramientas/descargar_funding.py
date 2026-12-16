#!/usr/bin/env python3
"""Historial de funding (~90 dias, el maximo publico) de cada perpetuo USDT-M.

    python herramientas/descargar_funding.py archivo_con_simbolos_separados_por_coma.txt

Escribe data/bitget/funding/<SIMBOLO>.csv (ts, rate). Solo endpoints publicos."""
import json,urllib.request,time,sys,os,csv
syms=open(sys.argv[1]).read().split(",")
out="data/bitget/funding"; os.makedirs(out,exist_ok=True)
def get(p):
    for i in range(4):
        try: return json.load(urllib.request.urlopen("https://api.bitget.com"+p,timeout=15))
        except Exception: time.sleep(1.5*(i+1))
    return {"data":[]}
for k,s in enumerate(syms):
    rows=[]
    for pg in range(1,6):
        d=get(f"/api/v2/mix/market/history-fund-rate?symbol={s}&productType=USDT-FUTURES&pageSize=100&pageNo={pg}").get("data") or []
        rows+=d; time.sleep(0.12)
        if len(d)<100: break
    with open(f"{out}/{s}.csv","w",newline="") as f:
        w=csv.writer(f); w.writerow(["ts","rate"])
        for r in sorted(rows,key=lambda r:int(r["fundingTime"])): w.writerow([r["fundingTime"],r["fundingRate"]])
    if k%100==0: print(k,s,len(rows),flush=True)
print("done")
