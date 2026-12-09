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
def render(snapshot,cache,root):
    ids=ids_for(snapshot)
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
        manifest={'id':aid,'version':'1.0.0','name':name,'description':'Curated movie catalogs. Metadata from TMDB; not endorsed or certified by TMDB. Catalog only; no streams.','resources':['catalog'],'types':['movie'],'catalogs':[{'id':slug(n),'type':'movie','name':n,'pageSize':SIZE,'extra':[{'name':'skip','isRequired':False}]} for n in LAYOUT],'behaviorHints':{'configurable':False,'configurationRequired':False}}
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
    c['1']['imdb']=c['2']['imdb']
    with tempfile.TemporaryDirectory() as tmp:
        report=render(s,c,tmp)
        assert report['tmdb_id_fallback']==2 and len(read(pathlib.Path(tmp)/'central/manifest.json')['catalogs'])==17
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
