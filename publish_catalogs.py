"""Publish both catalog-only Stremio/Nuvio addons from the validated snapshot."""
import argparse, json, os, pathlib, re, shutil, tempfile, threading, time
import urllib.parse, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

LAYOUT=['New & Trending','Daily Shuffle','Forgotten Favs','Must Watch','Comedy','Action','Adventure','Crime & Thriller','Drama','Comics Plus','Sci-Fi','Romance','Music','Sports','War & History','Horror','Family & Kids']
APPS={'major':('central','com.kevin.moviecentral','Movie Central'),'minor':('beyond','com.kevin.moviecentral.beyond','Movie Central: Beyond')}
SIZE=50
BANNER='https://raw.githubusercontent.com/kmortz24-star/Movie-Central/main/Movie%20Central%20Cinematic%20Streaming%20Banner.png'

def slug(s):return re.sub(r'[^a-z0-9]+','-',s.lower()).strip('-')
def read(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def write(p,data):
    p=pathlib.Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
def ids_for(s):
    assert s['layout']==LAYOUT and set(s['catalogs'])==set(APPS)
    ids=set()
    for rows in s['catalogs'].values():
        assert list(rows)==LAYOUT
        for name,items in rows.items():
            assert len(items)==len(set(items)) and all(str(x).isdigit() for x in items)
            if name=='Daily Shuffle':assert len(items)==395
            if name=='Forgotten Favs':assert len(items)==784
            if name=='Must Watch':assert len(items)==448
            if name=='New & Trending':assert len(items)<=250
            ids.update(map(str,items))
    return ids
class Client:
    def __init__(self,key):self.key=key;self.lock=threading.Lock();self.next=0
    def movie(self,i):
        url='https://api.themoviedb.org/3/movie/'+i+'?'+urllib.parse.urlencode({'api_key':self.key,'language':'en-US'})
        for n in range(5):
            with self.lock:
                delay=self.next-time.monotonic()
                if delay>0:time.sleep(delay)
                self.next=time.monotonic()+.125
            try:
                with urllib.request.urlopen(url,timeout=35) as r:return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code in (401,403,404):raise RuntimeError('TMDB HTTP '+str(e.code)+' for movie '+i) from None
                delay=e.headers.get('Retry-After','')
                wait=min(120,int(delay)) if delay.isdigit() else 2**n
                if e.code==429:
                    with self.lock:self.next=max(self.next,time.monotonic()+wait)
                time.sleep(wait)
            except (OSError,ValueError):time.sleep(2**n)
        raise RuntimeError('Metadata request failed for '+i)
def compact(m):
    assert m.get('title') and m.get('id')
    r={'name':m['title'],'type':'movie','imdb':m.get('imdb_id') or '',
       'releaseInfo':str(m.get('release_date') or '')[:4],
       'description':m.get('overview') or '',
       'genres':[x['name'] for x in m.get('genres',[]) if x.get('name')]}
    for k,src,size in [('poster','poster_path','w500'),('background','backdrop_path','w1280')]:
        if m.get(src):r[k]='https://image.tmdb.org/t/p/'+size+m[src]
    return r
# Genre-boundary policy: catalog-only, preserving original source ranks.
CRIME_HORROR_KEEP=set("""tt0289765 tt0091474 tt0102926 tt0367959 tt1758810 tt14138650 tt26753003 tt8633478 tt10059518 tt0107034 tt0802948 tt9419834 tt0097162 tt1772264 tt0161081 tt0080661 tt0084732 tt3203528 tt22375054 tt0160184 tt9794630 tt0947798 tt1675192 tt1437358""".split())
CRIME_COMEDY_KEEP=set("""tt8367814 tt0070735 tt3532216 tt3799694 tt5439796 tt1931533 tt1980209 tt1704573 tt0072288 tt1045772 tt0095031 tt0125022 tt2172985 tt1320239 tt0196216 tt1663207 tt0404978 tt0086960 tt20215968 tt0095159 tt0110955 tt2078599 tt0097481 tt19356262 tt19841734""".split())
CRIME_COMEDY_EXCLUDE=set("""tt0381707 tt3228774 tt1723121 tt2294449 tt1232829 tt1469304 tt1386588 tt0080455 tt0095705 tt0102510 tt0110622 tt3402138 tt0098627 tt0430304 tt2561572 tt2024432 tt0118655 tt0212346 tt1499658 tt0490086 tt4481514 tt0116126 tt0071771""".split())
# Reviewed creature, disaster and survival-adventure crossovers from the launch catalogs.
CRIME_ADVENTURE_EXCLUDE=set("""tt8041270 tt4881806 tt0163025 tt0369610 tt0107290 tt0119567 tt1424381 tt0093773 tt0100403 tt3829266 tt0090605 tt0314111 tt1060277 tt0407304 tt1440129 tt0319262 tt7737786 tt14850054 tt0120461 tt0118928 tt0298814 tt0116040 tt5758778 tt1454468 tt1951265 tt1392170 tt4500922 tt1790864 tt1318514 tt2103281 tt23558280 tt11866324 tt1564585 tt1470827 tt0116409 tt6306064 tt3758172 tt1601913 tt2351310 tt5246700""".split())
def crime_eligible(m):
    genres=m.get('genres',[])
    imdb=m.get('imdb','')
    if imdb in CRIME_ADVENTURE_EXCLUDE or re.match(r'^Jurassic (?:Park|World)\b',m.get('name',''),re.I):return False
    if 'Horror' in genres and imdb not in CRIME_HORROR_KEEP:return False
    if imdb in CRIME_COMEDY_EXCLUDE:return False
    if genres and genres[0]=='Comedy' and not {'Thriller','Mystery'}.intersection(genres) and imdb not in CRIME_COMEDY_KEEP:return False
    return True

def apply_crime_boundary(snapshot,cache):
    for app,rows in snapshot['catalogs'].items():
        old=rows['Crime & Thriller']
        rows['Crime & Thriller']=[i for i in old if crime_eligible(cache[str(i)])]
        print(f'{app}: Crime & Thriller {len(old)} -> {len(rows["Crime & Thriller"])}',flush=True)

# Light Sci-Fi cleanup: explicit crossovers only, no blanket horror/comedy ban.
SCIFI_EXCLUDE=set("""tt10345590 tt27552099 tt10954984 tt16366836 tt7097896 tt5108870 tt0144814 tt0218553 tt2117905 tt11242218 tt0848557 tt26657236""".split())
SCIFI_DEMOTE=set("""tt0387808 tt0066921 tt0096928 tt1086064 tt0101452""".split())
def apply_scifi_boundary(snapshot,cache):
    for app,rows in snapshot['catalogs'].items():
        old=rows['Sci-Fi']
        kept=[i for i in old if cache[str(i)].get('imdb','') not in SCIFI_EXCLUDE]
        # Move only the reviewed comedy/drama crossovers; keep others in relative order.
        delayed=[(p,i) for p,i in enumerate(kept) if cache[str(i)].get('imdb','') in SCIFI_DEMOTE]
        result=[i for i in kept if cache[str(i)].get('imdb','') not in SCIFI_DEMOTE]
        for p,i in delayed:
            result.insert(min(len(result),p+100),i)
        assert len(result)==len(set(result)) and set(result)==set(kept)
        rows['Sci-Fi']=result
        print(f'{app}: Sci-Fi {len(old)} -> {len(result)}; {len(delayed)} crossover demotions',flush=True)

# Must Watch is a curated recommendation row, not the objective Top Rated list.
# Exclude reviewed traditional Disney/Pixar animated features from both apps.
MUST_WATCH_DISNEY_EXCLUDE=set("12 10674 862 812 585 10193 269149 14160 150540 10681 9806 177572 10020 8587 354912 2062".split())
def apply_must_watch_boundary(snapshot):
    for app,rows in snapshot['catalogs'].items():
        old=rows['Must Watch']
        rows['Must Watch']=[i for i in old if str(i) not in MUST_WATCH_DISNEY_EXCLUDE]
        assert not MUST_WATCH_DISNEY_EXCLUDE.intersection(map(str,rows['Must Watch']))
        print(f'{app}: Must Watch {len(old)} -> {len(rows["Must Watch"])}',flush=True)

def render(snapshot,cache,root):
    apply_crime_boundary(snapshot,cache)
    apply_scifi_boundary(snapshot,cache)
    ids_for(snapshot)  # Validate original engine snapshot before display-only exclusions.
    apply_must_watch_boundary(snapshot)
    ids={str(i) for rows in snapshot['catalogs'].values() for items in rows.values() for i in items}
    assert ids<=set(cache)
    seen={}; duplicates=set()
    for i in sorted(ids,key=int):
        imdb=cache[i].get('imdb','')
        if re.fullmatch(r'tt\d+',imdb):
            if imdb in seen:duplicates.update([seen[imdb],i])
            else:seen[imdb]=i
    metas={}
    for i in ids:
        m=dict(cache[i]);imdb=m.pop('imdb','')
        m['id']=imdb if re.fullmatch(r'tt\d+',imdb) and i not in duplicates else 'tmdb:'+i
        assert m.get('name') and m['type']=='movie'
        metas[i]=m
    assert len({m['id'] for m in metas.values()})==len(ids)
    root=pathlib.Path(root);root.mkdir(parents=True,exist_ok=True)
    (root/'.nojekyll').touch()
    report={'date':snapshot['source_date'],'rotation':snapshot['rotation'],'unique':len(ids),'tmdb_id_fallback':sum(m['id'].startswith('tmdb:') for m in metas.values()),'missing_posters':sum(not m.get('poster') for m in metas.values()),'apps':{}}
    for app,(folder,aid,name) in APPS.items():
        base=root/folder
        manifest={'id':aid,'version':'1.0.0','name':name,'description':'Curated movie catalogs. Metadata from TMDB; not endorsed or certified by TMDB. Catalog only; no streams.','resources':['catalog'],'types':['movie'],'catalogs':[{'id':slug(n),'type':'movie','name':'Heroes & Fantasy' if n=='Comics Plus' else n,'pageSize':SIZE,'extra':[{'name':'skip','isRequired':False}]} for n in LAYOUT],'behaviorHints':{'configurable':False,'configurationRequired':False}}
        if app=='major':manifest['logo']=BANNER
        write(base/'manifest.json',manifest)
        report['apps'][app]={}
        for n in LAYOUT:
            ordered=[metas[str(i)] for i in snapshot['catalogs'][app][n]]
            p=base/'catalog'/'movie'/slug(n)
            write(p.with_suffix('.json'),{'metas':ordered[:SIZE]})
            # Include the first empty page so pagination ends gracefully even at exact multiples.
            for start in range(0,((len(ordered)+SIZE-1)//SIZE+1)*SIZE,SIZE):
                write(p/('skip='+str(start)+'.json'),{'metas':ordered[start:start+SIZE]})
            rebuilt=[]
            for start in range(0,len(ordered),SIZE):rebuilt+=read(p/('skip='+str(start)+'.json'))['metas']
            assert rebuilt==ordered and read(p.with_suffix('.json'))['metas']==ordered[:SIZE]
            assert not read(p/('skip='+str(((len(ordered)+SIZE-1)//SIZE)*SIZE)+'.json'))['metas']
            report['apps'][app][n]=len(ordered)
    write(root/'build-report.json',report)
    (root/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Movie Central catalogs</title><h1>Movie Central catalogs</h1><p>Install these catalog-only manifests in Nuvio:</p><ul><li><a href="central/manifest.json">Movie Central</a></li><li><a href="beyond/manifest.json">Movie Central: Beyond</a></li></ul><p>Metadata from TMDB. Not endorsed or certified by TMDB.</p>',encoding='utf-8')
    return report
def self_test():
    s={'source_date':'2026-12-08','rotation':0,'layout':LAYOUT,'catalogs':{}}
    c={str(i):{'name':'Fixture '+str(i),'type':'movie','imdb':'tt'+str(i),'releaseInfo':'2026'} for i in range(1,785)}
    for a in APPS:
        s['catalogs'][a]={n:list(c)[:{'Daily Shuffle':395,'Forgotten Favs':784,'Must Watch':448}.get(n,100)] for n in LAYOUT}
    assert not crime_eligible({'name':'Jurassic World Dominion','genres':['Adventure','Science Fiction','Thriller'],'imdb':'tt8041270'})
    assert not crime_eligible({'name':'Jurassic World: Future Installment','genres':['Adventure','Thriller']})
    assert not crime_eligible({'name':'The Day After Tomorrow','genres':['Science Fiction','Thriller'],'imdb':'tt0319262'})
    assert crime_eligible({'name':'Source Code','genres':['Thriller','Science Fiction','Mystery'],'imdb':'tt0945513'})
    assert crime_eligible({'name':'Casino Royale','genres':['Adventure','Action','Thriller'],'imdb':'tt0381061'})
    assert not crime_eligible({'genres':['Crime','Horror','Mystery'],'imdb':'tt0117571'})
    assert not crime_eligible({'genres':['Horror','Thriller'],'imdb':'tt0387564'})
    assert not crime_eligible({'genres':['Comedy','Crime'],'imdb':'tt0381707'})
    assert crime_eligible({'genres':['Crime','Thriller','Horror'],'imdb':'tt0289765'})
    assert crime_eligible({'genres':['Comedy','Crime'],'imdb':'tt8367814'})
    assert crime_eligible({'genres':['Crime','Thriller'],'imdb':'tt0114369'})
    sci={'catalogs':{'major':{'Sci-Fi':['1','2','3','4']}}}
    apply_scifi_boundary(sci,{'1':{'imdb':'tt0387808'},'2':{'imdb':'tt10954984'},'3':{'imdb':'tt0078748'},'4':{'imdb':'tt1677720'}})
    assert sci['catalogs']['major']['Sci-Fi']==['3','4','1']
    fixture={'catalogs':{a:{'Must Watch':['10020','324857','8587','10681','569094'],'Family & Kids':['10020','8587','10681']} for a in APPS}}
    apply_must_watch_boundary(fixture)
    for rows in fixture['catalogs'].values():
        assert rows['Must Watch']==['324857','569094']
        assert rows['Family & Kids']==['10020','8587','10681']
    c['1']['imdb']=c['2']['imdb']
    with tempfile.TemporaryDirectory() as tmp:
        report=render(s,c,tmp)
        assert report['tmdb_id_fallback']==2 and len(read(pathlib.Path(tmp)/'central/manifest.json')['catalogs'])==17
        for a in APPS:
            assert report['apps'][a]['Must Watch']==448-sum(str(i) in MUST_WATCH_DISNEY_EXCLUDE for i in range(1,449))
        for folder in ('central','beyond'):
            cats=read(pathlib.Path(tmp)/folder/'manifest.json')['catalogs']
            assert [c['name'] for c in cats if c['id']=='comics-plus']==['Heroes & Fantasy']
        assert len(read(pathlib.Path(tmp)/'central/catalog/movie/comedy/skip=50.json')['metas'])==50
        assert read(pathlib.Path(tmp)/'central/catalog/movie/comedy/skip=100.json')['metas']==[]
    print('PASS: two manifests, exact order, 50-title pagination, empty terminal page, unique IDs')
def main():
    p=argparse.ArgumentParser();p.add_argument('--snapshot',default='Catalog-Live.json');p.add_argument('--cache',default='.metadata-cache/movies.json');p.add_argument('--output',default='site');p.add_argument('--self-test',action='store_true');a=p.parse_args()
    if a.self_test:self_test();return
    s=read(a.snapshot);ids=ids_for(s);path=pathlib.Path(a.cache);cache=read(path) if path.exists() else {}
    missing=sorted(ids-set(cache),key=int)
    print(f'{len(ids)} unique catalog titles, {len(missing)} metadata requests needed',flush=True)
    if missing:
        key=os.environ.get('TMDB_API_KEY')
        if not key:raise RuntimeError('TMDB_API_KEY required')
        client=Client(key)
        with ThreadPoolExecutor(max_workers=8) as pool:
            for j,(i,m) in enumerate(zip(missing,pool.map(client.movie,missing)),1):
                assert str(m['id'])==i
                cache[i]=compact(m)
                if j%500==0:write(path,cache);print(f'{j}/{len(missing)} metadata requests completed',flush=True)
        write(path,cache)
    out=pathlib.Path(a.output)
    if out.exists():shutil.rmtree(out)
    print(json.dumps(render(s,cache,out),indent=2))
if __name__=='__main__':main()
