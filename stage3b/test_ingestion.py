import datetime as dt
import refresh as r
import genre_ingestion as i
D=dt.date; parse=dt.datetime.fromisoformat; launch=D(2026,12,8)
p=r.initial(); original=p['snapshot']; w=r.refresh(p,{},p['rows'],parse('2026-12-09T05:00:00-05:00'),launch)
assert len(w['additions'])==70 and len(w['ingestion_audit'])==112
assert i.score(6.8,80,0)>i.score(6.8,80,28)>i.score(6.8,80,56)==i.score(6.8,80,100)==i.score(6.8,80)
assert i.score(8.0,500,56)>i.score(6.8,80,56)
for name,ids in r.BASE['genres'].items():
 original_set=set(ids); assert [x for x in w['genre_baseline'][name] if x in original_set]==ids
 assert len(w['genre_baseline'][name])==len(set(w['genre_baseline'][name]))
for app,services in r.GROUPS.items():
 for g,ids in w['genre_baseline'].items():assert set(w['snapshot']['catalogs'][app][g])=={x for x in ids if set(w['history'][x]['current'])&services}
 assert len(w['snapshot']['catalogs'][app]['Daily Shuffle'])==395
 assert set(w['snapshot']['catalogs'][app]['Must Watch'])==set(original['catalogs'][app]['Must Watch'])
 assert set(w['snapshot']['catalogs'][app]['Forgotten Favs'])==set(original['catalogs'][app]['Forgotten Favs'])
x=r.refresh(w,{},w['rows'],parse('2026-12-10T05:00:00-05:00'),launch)
assert x['genre_baseline']==w['genre_baseline'] and x['additions']==w['additions']
for app in r.GROUPS:
 for g in r.BASE['genres']:assert x['snapshot']['catalogs'][app][g]==w['snapshot']['catalogs'][app][g]
z=r.refresh(x,{},x['rows'],parse('2027-01-13T05:00:00-05:00'),launch)
assert z['snapshot']['rotation']==6
for app,services in r.GROUPS.items():
 for g,ids in z['genre_baseline'].items():assert z['snapshot']['catalogs'][app][g]==[x for x in ids if set(z['history'][x]['current'])&services]
print('PASS: 70 new features, 112 genre entries; original relative orders preserved, both 395-title Daily Shuffles, curated rows protected, weekly-only reassessment, sixth-week reset, 8-week boost expiry.')
