"""Stops a damaged stock file from replacing the live shop."""
import json,sys
try:
    d=json.load(open('site/stock.json',encoding='utf-8'));rows=d['rows']
    assert rows and isinstance(d['at'],(int,float))
    for r in rows:assert len(r)==12 and all(isinstance(x,str) for x in r[:7]) and r[2] and r[7]>0 and r[8]>0
except Exception as e:sys.exit(f'site/stock.json is not a stock file made by update.html: {e!r}')
print(len(rows),'listings')
