"""Install the isolated Stage 3B module into an extracted Stage 3A engine."""
import pathlib, shutil, sys
root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else 'engine')
source=pathlib.Path(__file__).resolve().parent
p=root/'refresh.py'; s=p.read_text()
def replace(before,after):
    global s
    if s.count(before)!=1:raise ValueError('Unexpected engine revision: '+before[:80])
    s=s.replace(before,after)
replace('import new_trending as nt','import new_trending as nt\nimport genre_ingestion as ingestion')
replace('    engine.DATA={**INPUT,',"    weekly=rotation!=old['rotation']\n    additions=ingestion.update(BASE['genres'],BASE['movies'],INPUT['metadata'],prev.get('additions',{}),scored,day,launch,weekly)\n    if weekly:\n        genre_baseline,ingestion_audit=ingestion.insert(BASE['genres'],additions,INPUT['metadata'],day)\n    else:\n        genre_baseline=prev.get('genre_baseline',BASE['genres']);ingestion_audit=prev.get('ingestion_audit',[])\n    engine.DATA={**INPUT,")
replace("for n,ids in BASE['genres'].items()",'for n,ids in genre_baseline.items()')
replace('existing baseline only.','weekly recent-feature ingestion; original baseline protected.')
replace("return {'history':history,'rows':scored,'snapshot':snapshot,'launch_date':launch.isoformat()}","return {'history':history,'rows':scored,'snapshot':snapshot,'launch_date':launch.isoformat(),'additions':additions,'genre_baseline':genre_baseline,'ingestion_audit':ingestion_audit}")
# Restore six-week reset, with limited spacing of franchise-heavy display bases.
(root/'franchise_spacing.py').write_text("import re\nGROUPS = [\n ('shrek',r'^(shrek|puss in boots)'),('jumanji',r'^jumanji'),('sonic',r'^sonic the hedgehog'),('minions',r'^(despicable me|minions)'),('ice age',r'^ice age'),('museum',r'^night at the museum'),('lion king',r'^the lion king'),('toy story',r'^toy story'),('aladdin',r'^(aladdin|the return of jafar)'),('dolittle',r'^(doctor dolittle|dr\\. dolittle|dolittle)'),('frozen',r'^frozen'),('nemo',r'^finding (nemo|dory)'),('dragon',r'^how to train your dragon'),('paddington',r'^paddington'),('madagascar',r'^madagascar'),('mario',r'^the super mario'),('monsters',r'^monsters[ ,]'),('pets',r'^the secret life of pets'),('mighty ducks',r'^(the mighty ducks|d[23]: the mighty ducks)'),('wonka',r'^(willy wonka|charlie and the chocolate factory|wonka)'),('karate kid',r'^the karate kid'),('incredibles',r'^(the incredibles|incredibles 2)'),('inside out',r'^inside out'),('cars',r'^cars(?: [23])?$'),('home alone',r'^home alone'),('bad guys',r'^the bad guys'),('angry birds',r'^the angry birds'),('spongebob',r'^the spongebob'),('potter',r'^(harry potter|fantastic beasts)'),('middle earth',r'^the (lord of the rings|hobbit)'),('batman',r'^(the dark knight|batman|the batman|joker|the lego batman)'),('superman',r'^(superman|man of steel|supergirl)'),('spider',r'^(spider-man|the amazing spider-man|venom|madame web)'),('avengers',r'^(the avengers|avengers)'),('star wars',r'^(star wars|the empire strikes back|return of the jedi|rogue one|solo: a star wars|the mandalorian)'),('star trek',r'^star trek'),('transformers',r'^(transformers|bumblebee)'),('terminator',r'^(the terminator|terminator)'),('jurassic',r'^(jurassic|the lost world: jurassic)'),('guardians',r'^guardians of the galaxy'),('x-men',r'^(x-men|x2$|logan$|the wolverine|dark phoenix)'),('deadpool',r'^deadpool'),('captain america',r'^captain america'),('thor',r'^thor'),('iron man',r'^iron man'),('ant-man',r'^ant-man'),('black panther',r'^black panther'),('doctor strange',r'^doctor strange'),('apes',r'planet of the apes'),('hunger games',r'^the hunger games'),('mortal kombat',r'^mortal kombat'),('aquaman',r'^aquaman'),('wonder woman',r'^wonder woman'),('suicide squad',r'^(the suicide squad|suicide squad)'),('justice league',r'^(justice league|zack snyder.s justice league)'),('shazam',r'^shazam'),('ghostbusters',r'^ghostbusters'),('dune',r'^dune'),('kick-ass',r'^kick-ass')]\ndef franchise(title):\n    return next((name for name,p in GROUPS if re.search(p,title,re.I)),None)\ndef spread_reset(ids,genre,metadata):\n    if genre not in ('Family & Kids','Comics Plus','Adventure'):return ids\n    pending=list(ids); out=[]; recent=[]\n    for _ in range(min(80,len(ids))):\n        def group(i):return franchise(metadata.get(i,{}).get('title',''))\n        j=next((j for j,i in enumerate(pending[:16]) if group(i) is None or group(i) not in recent),0)\n        i=pending.pop(j);out.append(i);recent=(recent+[group(i)])[-5:]\n    result=out+pending\n    assert len(result)==len(ids) and set(result)==set(ids)\n    return result\n")
replace('import genre_ingestion as ingestion','import genre_ingestion as ingestion\nfrom franchise_spacing import spread_reset, franchise\nengine.RULES["Adventure"]=[(25,70),(50,110),(100,160),(150,230),(200,275),(250,350),(350,500),(500,750)]\ndef allowed(genre,i,metadata):\n    return genre!="Adventure" or franchise(metadata.get(i,{}).get("title",""))!="potter"')
replace("if set(history[i]['current'])&services] for n,ids","if set(history[i]['current'])&services and allowed(n,i,metadata)] for n,ids")
replace('ids if rotation%6==0 else engine.permute(ids,g,name,rotation)[0]','spread_reset(ids,name,metadata) if rotation%6==0 else engine.permute(ids,g,name,rotation)[0]')
# A removed movie must not abort a successful provider scan.
replace('class Client:', '''class MovieNotFound(Exception):
    pass

def fetch_movie_or_skip(fetch,i):
    try:
        return fetch(i)
    except MovieNotFound:
        print(f'TMDB 404: movie {i}; skipping unavailable title',flush=True)
        return i,[],None

class Client:''')
replace("if e.code in (401,403,404):raise RuntimeError(f'TMDB HTTP {e.code}') from None","if e.code==404 and path.startswith('movie/'):raise MovieNotFound(path) from None\n                if e.code in (401,403,404):raise RuntimeError(f'TMDB HTTP {e.code}') from None")
replace('    def fetch(i):','    def fetch_raw(i):')
replace("    ids=sorted(set(BASE['movies'])|set(prev['history'])|candidates,key=int)","    def fetch(i):return fetch_movie_or_skip(fetch_raw,i)\n    ids=sorted(set(BASE['movies'])|set(prev['history'])|candidates,key=int)")
replace('        for i,services,row in pool.map(fetch,changes):observed[i]=services;rows.append(row)','        for i,services,row in pool.map(fetch,changes):\n            observed[i]=services\n            if row:rows.append(row)')
p.write_text(s);shutil.copyfile(source/'genre_ingestion.py',root/'genre_ingestion.py');shutil.copyfile(source/'test_ingestion.py',root/'test_ingestion.py')
t=root/'test_ingestion.py'
test=t.read_text()
old="assert z['snapshot']['catalogs'][app][g]==[x for x in ids if set(z['history'][x]['current'])&services]"
new="assert z['snapshot']['catalogs'][app][g]==r.spread_reset([x for x in ids if set(z['history'][x]['current'])&services],g,r.engine.DATA['metadata'])"
if test.count(old)!=1:raise ValueError('Unexpected week-six test revision')
t.write_text(test.replace(old,new).replace("if set(w['history'][x]['current'])&services}","if set(w['history'][x]['current'])&services and r.allowed(g,x,r.engine.DATA['metadata'])}").replace("if set(z['history'][x]['current'])&services],g","if set(z['history'][x]['current'])&services and r.allowed(g,x,r.engine.DATA['metadata'])],g"))

# Verify movie 404s are isolated, while unrelated failures still propagate.
with t.open('a') as f:
    f.write("""
def missing_movie(i):
    raise r.MovieNotFound(i)
assert r.fetch_movie_or_skip(missing_movie,'123')==('123',[],None)
assert r.fetch_movie_or_skip(lambda i:(i,['Netflix'],{'id':i}),'124')==('124',['Netflix'],{'id':'124'})
def auth_failure(i):
    raise RuntimeError('TMDB HTTP 401')
try:
    r.fetch_movie_or_skip(auth_failure,'125')
except RuntimeError as exc:
    assert str(exc)=='TMDB HTTP 401'
else:
    raise AssertionError('Authentication failure must propagate')
print('PASS: movie 404 isolated; normal result and authentication errors preserved')
""")

# Optional approved Beyond restoration: only activate when the reviewed allowlist is present.
# Keep source ranking order, existing provider membership, and all shuffle policies.
restore_file=source.parent/'Beyond-Restoration.json'
if restore_file.exists():
    import json
    cfg=json.loads(restore_file.read_text())
    base=json.loads((root/'baseline.json').read_text())
    restored=cfg['genres']
    assert cfg['version']==1 and set(restored)==set(base['genres'])
    assert sum(map(len,restored.values()))==cfg['approved_genre_placements']==2057
    assert len(set().union(*map(set,restored.values())))==cfg['approved_unique_movies']==1236
    for g,ids in restored.items():
        assert len(ids)==len(set(ids)) and set(ids)<=set(base['genres'][g])
        assert ids==[i for i in base['genres'][g] if i in set(ids)]
    (root/'Beyond-Restoration.json').write_text(json.dumps(cfg,separators=(',',':')))
    s=p.read_text()
    replace("ET=ZoneInfo('America/New_York')", """RESTORED={g:set(ids) for g,ids in read('Beyond-Restoration.json')['genres'].items()}
def genre_member(app,genre,i,history,services,metadata):
    return allowed(genre,i,metadata) and (bool(set(history[i]['current'])&services) or (app=='minor' and i in RESTORED.get(genre,set())))
ET=ZoneInfo('America/New_York')""")
    replace("if set(history[i]['current'])&services and allowed(n,i,metadata)] for n,ids",
            "if genre_member(g,n,i,history,services,metadata)] for n,ids")
    p.write_text(s)
    test=t.read_text()
    for state in ('w','z'):
        old=f"set({state}['history'][x]['current'])&services and r.allowed(g,x,r.engine.DATA['metadata'])"
        new=f"r.genre_member(app,g,x,{state}['history'],services,r.engine.DATA['metadata'])"
        assert test.count(old)==1, ('Unexpected restoration test revision',state)
        test=test.replace(old,new)
    t.write_text(test)
    with t.open('a') as f:
        f.write("""
for g,ids in r.RESTORED.items():
    assert ids <= set(w['snapshot']['catalogs']['minor'][g])
    assert ids <= set(x['snapshot']['catalogs']['minor'][g])
    assert ids <= set(z['snapshot']['catalogs']['minor'][g])
    assert ids <= set(z['genre_baseline'][g])
    for movie in ids:
        assert (movie in z['snapshot']['catalogs']['major'][g]) == (bool(set(z['history'][movie]['current']) & r.GROUPS['major']) and r.allowed(g,movie,r.engine.DATA['metadata']))
print('PASS: 1236 approved Beyond titles survive weekly rotation and six-week reset; major provider membership preserved')
""")
