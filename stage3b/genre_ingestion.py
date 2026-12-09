"""Conservative new-feature ingestion. Baseline title order is never rewritten."""
import math, re, datetime as dt
from collections import defaultdict
import new_trending as nt

GENRE_IDS={'Comedy':35,'Action':28,'Adventure':12,'Drama':18,'Sci-Fi':878,'Romance':10749,'Music':10402,'Horror':27,'Family & Kids':10751}
SPORTS={'sports','sport','american football','american football coach','baseball','basketball','boxing','ice hockey','soccer','football (soccer)','wrestling','martial arts tournament','tennis','auto racing','motor racing','golf','olympic games','olympics','sports team','sports competition','sports documentary','mixed martial arts'}
COMICS={'superhero','superhero team','based on comic','based on graphic novel','marvel cinematic universe','dc extended universe','dc universe','star wars','space opera franchise'}

def categories(row):
    tags=row.get('genres') or []; g=set(tags); kw={nt.norm(x) for x in row.get('keywords',[])}; title=nt.norm(row['title']); comic=bool(kw&COMICS)
    if nt.classify(row)[0]!='Feature':return []
    if re.search(r'\b(?:wwe|aew|ufc|bellator)\b',title) or kw&{'professional wrestling event','mixed martial arts event','sports event'}:return []
    if row.get('original_language') not in ('en',None,'') and .3*nt.rank_strength(row.get('day_rank'))+.7*nt.rank_strength(row.get('week_rank'))<.66:return []
    out=[]
    for name,code in GENRE_IDS.items():
        if code not in g:continue
        if name=='Comedy' and (tags.index(35)>1 or 27 in g or 10749 in g and tags[0]==10749):continue
        if name=='Action' and comic:continue
        if name=='Adventure' and (16 in g or 10751 in g and tags[0]==10751):continue
        if name=='Horror' and (10751 in g or 16 in g or 35 in g and tags[0]==35):continue
        if name=='Family & Kids' and (27 in g or re.search(r'\bharry potter\b',title)):continue
        if name=='Drama' and tags.index(18)>1:continue
        out.append(name)
    if g&{80,53,9648} and (27 not in g or tags[0] in {80,53,9648}):out.append('Crime & Thriller')
    if g&{10752,36}:out.append('War & History')
    if kw&SPORTS and 99 not in g:out.append('Sports')
    if comic and (16 not in g or 'spider-verse' in title):out.append('Comics Plus')
    if 10402 not in g and kw&{'musical','rock band','music biopic','musician','singer','music band'}:out.append('Music')
    return list(dict.fromkeys(out))

def score(rating,votes,age=None):
    votes=max(0,float(votes or 0));rating=float(rating or 0)
    quality=(rating*votes+6.2*35)/(votes+35)
    # Temporary recognition credit fades linearly. It never manufactures a high rating.
    credit=450*max(0,1-max(0,age)/56)*max(0,min(1,(quality-5.5)/1.2)) if age is not None else 0
    recognition=min(1,math.log1p(votes+credit)/math.log1p(5000))
    return quality+1.20*recognition+(0.75*max(0,1-max(0,age)/56)*max(0,min(1,(quality-5.5)/1.2)) if age is not None else 0)

def insert(base, additions, metadata, today):
    result={};audit=[]
    for g,ids in base.items():
        old_scores=[score(metadata.get(i,{}).get('rating'),metadata.get(i,{}).get('votes')) for i in ids]
        buckets=defaultdict(list)
        for i,r in additions.items():
            if g not in r['categories']:continue
            age=(today-nt.d(r['home_date'])).days
            s=score(r.get('rating'),r.get('votes'),age)
            # Empirical insertion percentile, not a reranking of the curated movies.
            pos=sum(x>s for x in old_scores)
            buckets[pos].append((s,i))
        out=[]
        for pos in range(len(ids)+1):
            for s,i in sorted(buckets[pos],key=lambda x:(-x[0],int(x[1]))):
                out.append(i);audit.append({'genre':g,'id':i,'title':additions[i]['title'],'rank':len(out),'baseline_size':len(ids),'score':round(s,3)})
            if pos<len(ids):out.append(ids[pos])
        old_set=set(ids);assert [x for x in out if x in old_set]==ids and len(out)==len(set(out))
        result[g]=out
    return result,audit

def update(base,movies,metadata,old,rows,today,launch,weekly):
    # Do not reclassify or resurrect baseline titles. Only ingest genuinely recent releases.
    if not weekly:return old
    additions=dict(old)
    for row in rows:
        i=str(row['id']);home=nt.d(row.get('home_date'));orig=nt.d(row.get('original_release'))
        if i in additions:
            additions[i]={**additions[i],'rating':row.get('rating'),'votes':row.get('votes')};continue
        if not row.get('votes') or i in movies or not home or not orig or not 0<=(today-home).days<=84 or not 0<=(home-orig).days<=365:continue
        if home<launch-dt.timedelta(days=84):continue
        if not set(row.get('history',{}).get('current',[]))&(nt.MAJOR|nt.MINOR):continue
        cats=categories(row)
        if cats:additions[i]={'title':row['title'],'home_date':home.isoformat(),'rating':row.get('rating'),'votes':row.get('votes'),'categories':cats}
    return additions
