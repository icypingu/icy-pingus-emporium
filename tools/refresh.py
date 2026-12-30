"""Rebuild market.json and card pictures from TCG Tracking (https://openapi.tcgtracking.com).
usage: python3 refresh.py OUT_DIR [files saved from the site's database, holding shops/<id>/parts documents]
OUT_DIR keeps market.json, new.txt (the files to publish this time), sheets.json (which picture sits where) and s/ (picture sheets).
Pictures are packed 25 to a sheet, s/<n>.jpg, so thousands of cards need few files. A published sheet never changes: new cards start a new one.
Needs Pillow."""
import sys,json,re,time,io,urllib.request
from PIL import Image,ImageOps,ImageFilter
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
API='https://openapi.tcgtracking.com/v1';CDN='https://cdn.tcgtracking.com/product/%d_200w.jpg';NEW_IMAGES=3200;GRID=5;W,H=200,280
# TCG Tracking has no real picture of these packs, so use the publisher's own artwork from gatcg.com
GA='https://ga-mainsite-common.s3.us-west-2.amazonaws.com/media/'
ART={559295:GA+'sp2_cover_3b791842a3.jpg',641231:GA+'SP_3_Header_8ef55e7a39.png'}
# alternate arts are featured first
ALT=re.compile(r'alternate art|alt\.? art|alternative art|overnumbered|\(parallel|\(manga|showcase|signature|special art|\(SP\)',re.I)
# marks.json holds the outlines of the SAMPLE marks printed on some publishers' pictures; these two carry one in an unusual place
MARKS=json.loads((Path(__file__).parent/'marks.json').read_text());MARKED={533692,629887}
def sample_mark(im):
    'True when the picture has SAMPLE printed across it'
    q=im.convert('L').resize((100,140)).load()
    for m in MARKS:
        x0,y0,x1,y1=m['box'];c=m['clip'];lim=lambda v:max(-c,min(c,v));spots=[(x,y) for y in range(y0,y1) for x in range(x0,x1)]
        a=[lim(q[x+1,y]-q[x-1,y]) for x,y in spots]+[lim(q[x,y+1]-q[x,y-1]) for x,y in spots];b=m['edge']
        p,r=sum(a)/len(a),sum(b)/len(b);d=(sum((v-p)**2 for v in a)*sum((v-r)**2 for v in b))**.5
        if d and sum((v-p)*(w-r) for v,w in zip(a,b))/d>.18:return True
    return False
# no picture of these printings, so use the same card and artwork from another printing
TWIN={489387:488603,489431:488601,516625:229907,516624:231022,516626:245671,516627:244305}
def pack(im):
    'wide artwork with the pack name in the middle, set on a tall blurred copy of itself'
    back=ImageOps.fit(im,(W,H)).filter(ImageFilter.GaussianBlur(9));w,h=im.size;x=(w-640)//2
    front=im.crop((x,0,x+640,h)).resize((W,W*h//640));back.paste(front,(0,(H-front.height)//2));return back
CND={'Near Mint':'NM','Lightly Played':'LP','Moderately Played':'MP','Heavily Played':'HP','Damaged':'DM'}
P,M,Y=3,1,2
# the site's 41 sample cards, in order: category, set id, name, number, condition
SAMPLES=[(P,604,n,c,k) for n,c,k in[('Blastoise','002','MP'),('Charizard','004','MP'),('Venusaur','015','LP'),('Pikachu','058','LP')]]\
+[(P,23237,n,c,k) for n,c,k in[('Bulbasaur','001','NM'),('Charmander','004','NM'),('Squirtle','007','NM'),('Pikachu','025','NM'),('Jigglypuff','039','NM'),('Psyduck','054','NM'),('Gengar','094','NM'),('Lapras','131','LP'),('Snorlax','143','NM'),('Mew ex','151','NM'),('Charmander','168','NM'),('Charizard ex','199','NM'),('Mew ex','205','LP')]]\
+[(P,2848,n,c,k) for n,c,k in[('Flareon VMAX','018','NM'),('Glaceon VMAX','041','NM'),('Umbreon V','094','NM'),('Rayquaza V','110','LP')]]\
+[(P,23821,n,c,'NM') for n,c in[('Glaceon ex','026'),('Umbreon ex','060'),('Eevee ex','075')]]\
+[(P,23353,n,c,'NM') for n,c in[('Charizard ex','054'),('Ultra Ball','091')]]\
+[(M,69,'Lightning Bolt','','LP'),(M,58,'Counterspell','','LP'),(M,58,'Brainstorm','','LP'),(M,2199,'Llanowar Elves','','NM'),(M,58,'Swords to Plowshares','','LP'),(M,94,'Rhystic Study','','MP')]\
+[(Y,330,'Blue-Eyes White Dragon','LOB-001','MP'),(Y,330,'Dark Magician','LOB-005','MP'),(Y,255,'Kuriboh','MRD-071','LP')]\
+[(P,23237,'Pikachu','025','LP'),(P,23237,'Lapras','131','NM'),(P,23237,'Charizard ex','199','LP'),(P,2848,'Umbreon V','094','LP'),(M,69,'Lightning Bolt','','NM'),(M,94,'Rhystic Study','','NM')]
def get(u,raw=False):
    for i in range(3):
        try:
            b=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'card-price-refresh/1.0'}),timeout=30).read()
            return b if raw else json.loads(b)
        except Exception as e:
            if getattr(e,'code',0)==404 or i==2:raise
            time.sleep(2*(i+1))
def rows_in(x):
    if isinstance(x,dict):
        for k,v in x.items():
            if k=='rows' and isinstance(v,(str,list)):yield from json.loads(v) if isinstance(v,str) else v
            else:yield from rows_in(v)
    elif isinstance(x,list):
        for v in x:yield from rows_in(v)
def docs(path):
    t=Path(path).read_text()
    try:return [json.loads(t)]
    except ValueError:ds=[json.loads(l) for l in t.splitlines() if l.strip().startswith('{')]
    # an older upload's parts can still be there: keep the newest upload only
    dated=[d for d in ds if d.get('updatedAt') and '-' in str(d.get('id'))]
    if len(dated)<len(ds) or not ds:return ds
    ver=lambda d:d['id'].rsplit('-',1)[0];new=ver(max(ds,key=lambda d:d['updatedAt']));return [d for d in ds if ver(d)==new]
norm=lambda s:re.sub(r'[^a-z0-9]','',s.lower().replace('é','e'))
def near_mint(product,x,field):
    'Near Mint market price (mkt) or lowest listing (low) for the same printing and language'
    return next((y.get(field) for y in product.values() if y['cnd']=='NM' and y['lng']==x['lng'] and y['vid']==x['vid']),None)
def set_code(a):
    'The code printed on the cards: BT-12 is BT12, EX-04 is EX4, BT01-03A is BT1-3, BT-25_PR is BT25. Empty when the abbreviation is no such code'
    a=re.sub(r'_PR$','',a or '')
    m=re.fullmatch(r'([A-Z]+)-?0*(\d+)-0*(\d+)[A-Z]?',a)
    if m:return f'{m[1]}{m[2]}-{m[3]}'
    m=re.fullmatch(r'([A-Z]+)-0*(\d+)',a)
    return f'{m[1]}{m[2]}' if m else a if re.fullmatch(r'[A-Z0-9/]{2,}',a) and a not in('DEMO','PROMO','PR') else ''
HUES='Red Blue Yellow Green Black Purple White Fury Calm Mind Body Chaos Order '
def color_of(p):
    'Colors printed on the card, joined with ; (Riftbound calls them domains, Grand Archive elements, Union Arena energy). Empty when it has none'
    e={re.sub(r'[^a-z]','',k.lower()):v for k,v in (p.get('ext_data') or {}).items()} if isinstance(p.get('ext_data'),dict) else {}
    v=next((e[k] for k in('color','domain','element','activationenergy') if e.get(k)),'')
    # written in several ways: Red;Blue, Red Blue or ['Red', 'Blue']
    return ';'.join(sorted({c.title() for c in re.findall('[A-Za-z]+',str(v))}-{'None','Colorless'},key=lambda c:(HUES+c+' ').index(c+' ')))
cardno=lambda n:(re.match(r'[A-Z]+\d*-\d+',(n or '').replace(' ','')) or [''])[0]
def level_of(p):
    'Digimon only: the level, or the kind of card (Tamer, Option) when it has none'
    e=p.get('ext_data');e=e if isinstance(e,dict) else {};v=str(e.get('LevelLv') or '').strip();t=e.get('CardType')
    return v if v.isdigit() else t if t in('Tamer','Option') else ''
DC='https://world.digimoncard.com/cards/?search=true&category='
def bandai_facts(nums):
    "Bandai's own card list, for new sets TCG Tracking has no details for yet: {card number: (color, level)}. One page holds a whole set"
    out={};pages={}
    def page(c):
        t=get(DC+c,True).decode('utf-8','replace')
        for b in re.split(r'class="cardNo">',t)[1:]:
            f=lambda c:(re.search(r'class="%s">\s*([^<]*?)\s*<'%c,b) or ['',''])[1]
            n=re.match(r'\s*([^\s<]+)',b)[1];lv=f('cardLv').replace('Lv.','');kind=f('cardType')
            out.setdefault(n,(color_of({'ext_data':{'Color':' '.join(re.findall(r'cardColor_[a-z]+">([A-Za-z]+)<',b))}}),lv if lv.isdigit() else kind if kind in('Tamer','Option') else 'None'))
        return t
    try:
        for c,t in re.findall(r'<option value="(\d{6})"[^>]*>([^<]*)',page('522040')):
            m=re.search(r'\[([A-Z]+)-?0*(\d+)',t)
            if m:pages.setdefault(m[1]+m[2],c)
        todo={pages.get(re.sub(r'^([A-Z]+)0*(\d+)-.*',r'\1\2',n)) for n in nums}-{None}
        with ThreadPoolExecutor(3) as ex:list(ex.map(page,todo))
        # numbered promos sit on a few pages of their own
        if any(n not in out for n in nums):
            with ThreadPoolExecutor(3) as ex:list(ex.map(page,('522901','522905','522201')))
    except Exception as e:print('Bandai card list not read:',e)
    return out
prices=lambda product,x:(near_mint(product,x,'mkt'),x.get('low'),near_mint(product,x,'low'))
def main(out,files):
    out=Path(out);(out/'s').mkdir(parents=True,exist_ok=True)
    stock={r[0]:r for f in files for d in docs(f) for r in rows_in(d)}
    want={(c,s) for c,s,*_ in SAMPLES};miss=[];codes={}
    if stock:
        cats={}
        for c in get(API+'/categories')['categories']:
            for n in(c['name'],c['display_name']):cats[norm(n)]=c['id'];cats.setdefault(norm(re.sub(r' TCG$','',n)),c['id'])
        need={(r[1],r[3]) for r in stock.values()};names={}
        for g in {g for g,_ in need}:
            c=cats.get(norm(g))
            if c:names[g]=(c,{norm(s['name']):(s['id'],s.get('abbreviation')) for s in get(f'{API}/{c}/sets')['sets']})
        for g,s in need:
            c,m=names.get(g,(0,{}));i,a=m.get(norm(s),(0,''))
            if set_code(a):codes.setdefault(g,{})[s]=set_code(a)
            if i:want.add((c,i))
            else:miss.append(f'{g}: {s}')
    def set_cards(w):
        # only the sample cards can't do without this list; for real stock it only brings the colors
        try:return get(f'{API}/{w[0]}/sets/{w[1]}/cards')['products']
        except Exception:
            if any(w==(c,s) for c,s,*_ in SAMPLES):raise
            return []
    with ThreadPoolExecutor(6) as ex:
        skus=dict(zip(want,ex.map(lambda w:get(f'{API}/{w[0]}/sets/{w[1]}/skus')['products'],want)))
        sets=want
        cards=dict(zip(sets,ex.map(set_cards,sets)))
    found={}
    for i,(c,s,name,num,cnd) in enumerate(SAMPLES):
        ps=[p for p in cards[c,s] if re.sub(r' - \d+/\d+$','',re.sub(r' \(.*\)$','',p['name']))==name and (not num or (p['number'] or '').split('/')[0].lstrip('0')==num.lstrip('0'))]
        ps.sort(key=lambda p:len(p['name']))
        if not ps:print('sample not found:',name,num);continue
        v=[x for x in skus[c,s].get(str(ps[0]['id']),{}).values() if x['cnd']==cnd and x['lng']=='EN' and x.get('mkt')]
        v.sort(key=lambda x:(x['var'] not in('Normal','Unlimited','Holofoil','Unlimited Holofoil'),-x.get('cnt',0)))
        found[f's{i}']=(ps[0]['id'],v[0]['mkt'] if v else None,*(prices(skus[c,s][str(ps[0]['id'])],v[0]) if v else (None,)*3),ps[0]['name'],v[0]['var'] if v else '')
    by={k:(int(p),x.get('mkt'),*prices(v,x)) for ps in skus.values() for p,v in ps.items() for k,x in v.items()}
    for k in stock:
        if k in by:found[k]=by[k]
    state=out/'sheets.json';place=json.loads(state.read_text()) if state.exists() else {}
    name=lambda k:(stock[k][2] if k in stock else found[k][3+2]).lower()
    order=sorted(found,key=lambda k:(k not in stock,name(k)))
    todo=[p for p in dict.fromkeys(found[k][0] for k in order) if str(p) not in place]
    # Digimon cards without a picture yet: Bandai's own card site has one by card number. Special artwork is left out, as the number alone gives the regular art
    bandai={}
    for k,r in stock.items():
        n=re.match(r'[A-Z]+\d*-\d+',r[4])
        if k in found and r[1]=='Digimon Card Game' and n and not ALT.search(r[2]) and not re.search('extended art|limited foil|box topper',r[2],re.I):bandai[found[k][0]]=n[0]
    def art(p):
        try:return get(CDN%TWIN.get(p,p),True)
        except Exception:
            if p not in bandai:raise
            return get('https://world.digimoncard.com/images/cardlist/card/%s.png'%bandai[p],True)
    def img(p):
        try:
            if p in ART:return p,pack(Image.open(io.BytesIO(get(ART[p],True))).convert('RGB'))
            return p,ImageOps.pad(Image.open(io.BytesIO(art(p))).convert('RGB'),(W,H),color='white')
        except Exception:return p,None
    with ThreadPoolExecutor(8) as ex:got=[x for x in ex.map(img,todo[:NEW_IMAGES]) if x[1]]
    sheet=max([v//GRID**2 for v in place.values()],default=-1)+1;new=[]
    for at in range(0,len(got),GRID**2):
        im=Image.new('RGB',(W*GRID,H*GRID),'white')
        for i,(p,x) in enumerate(got[at:at+GRID**2]):
            im.paste(x,(i%GRID*W,i//GRID*H));place[str(p)]=sheet*GRID**2+i
        im.save(out/'s'/f'{sheet}.jpg',quality=82,optimize=True,progressive=True);new.append(f's/{sheet}.jpg');sheet+=1
    state.write_text(json.dumps(place))
    # large pictures of the priciest cards in stock for each game, shown on the front of the shop (alternate arts first, ties go to the higher market price, pictures marked SAMPLE left out)
    (out/'h').mkdir(exist_ok=True);top={}
    for k,r in stock.items():
        if k in found and r[8]>0:top.setdefault(r[1],[]).append((not ALT.search(r[2]),-r[7],-(found[k][1] or 0),found[k][0]))
    def clean(p):
        if p in ART or p in MARKED:return False
        try:return not sample_mark(Image.open(io.BytesIO(get(CDN%p,True))))
        except Exception:return False
    def pick(a):
        ps=list(dict.fromkeys(x[-1] for x in sorted(a)));ok=[]
        for p in ps[:120]:
            if clean(p):ok.append(p)
            if len(ok)==4:break
        return ok or [p for p in ps if p not in ART][:4]
    with ThreadPoolExecutor(6) as ex:hero=[p for a in ex.map(pick,top.values()) for p in a]
    alt={found[k][0] for k,r in stock.items() if k in found and ALT.search(r[2])}
    for p in hero:
        f=out/'h'/f'{p}.jpg'
        if not f.exists():
            try:f.write_bytes(get(CDN.replace('200w','400w')%p,True));new.append(f'h/{p}.jpg')
            except Exception:pass
    # color and Digimon level by product: its own, then another printing's with the same card number, then what it had last time, then Bandai's list
    own={};same={};old={}
    if (out/'market.json').exists():
        for v in json.loads((out/'market.json').read_text()).get('cards',{}).values():
            if len(v)>7:old[v[0]]=v[6:8]
    for (c,_),ps in cards.items():
        for p in ps:
            own[p['id']]=x=(color_of(p),level_of(p) if c==63 else '');n=cardno(p.get('number'))
            for i in(0,1):
                if x[i] and n:same.setdefault((c,n,i),set()).add(x[i])
    cat={int(p):w[0] for w,ps in skus.items() for p in ps}
    def fact(k,i):
        p=found[k][0];t=same.get((cat.get(p),cardno(stock[k][4]) if k in stock else '',i),())
        return own.get(p,('',''))[i] or (next(iter(t)) if len(t)==1 else '') or old.get(p,('',''))[i]
    facts={k:[fact(k,0),fact(k,1)] for k in found}
    gaps={k:cardno(stock[k][4]) for k in stock if k in found and cat.get(found[k][0])==63 and cardno(stock[k][4]) and not all(facts[k])}
    if gaps:
        b=bandai_facts(set(gaps.values()))
        for k,n in gaps.items():
            if n in b:facts[k]=[x or y for x,y in zip(facts[k],b[n])]
            # these two families of cards are always Options, and the LM ones are missing from the list
            if not facts[k][1] and re.search(r'Memory Boost!|\bTraining\b',stock[k][2]):facts[k][1]='Option'
        print(len(gaps),'Digimon cards looked up on the Bandai list, not found:',sorted({n for k,n in gaps.items() if not all(facts[k])}))
    cardmap={k:[v[0],v[1],place.get(str(v[0]),-1),*v[2:5],*facts[k]] for k,v in found.items()}
    (out/'market.json').write_text(json.dumps({'at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'hero':[p for p in hero if (out/'h'/f'{p}.jpg').exists()],'alt':[p for p in hero if p in alt],'sets':codes,'cards':cardmap},separators=(',',':')))
    (out/'new.txt').write_text('\n'.join(['market.json']+new))
    print(f'{len(cardmap)} cards matched, {sum(v[1] is not None for v in found.values())} with a market price; stock rows {len(stock)}, unmatched {sum(k not in found for k in stock)}; {len(got)} new pictures on {len(new)} sheets, {len(todo)-len(got)} still missing')
    if miss:print('sets not found:',miss[:20])
    return found
if __name__=='__main__':
    # --no-samples leaves out the sample cards, for a site that always has real stock
    if '--no-samples' in sys.argv:SAMPLES.clear()
    f=main(*[(a[0],a[1:]) for a in [[x for x in sys.argv[1:] if x!='--no-samples']]][0])
    for k,v in f.items():
        if k[0]=='s':print(k,*v)
