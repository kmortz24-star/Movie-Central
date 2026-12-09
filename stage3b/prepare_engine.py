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
# Always shuffle weekly; the saved CSV baseline remains intact.
replace('ids if rotation%6==0 else engine.permute(ids,g,name,rotation)[0]','engine.permute(ids,g,name,rotation)[0]')
p.write_text(s);shutil.copyfile(source/'genre_ingestion.py',root/'genre_ingestion.py');shutil.copyfile(source/'test_ingestion.py',root/'test_ingestion.py')
# Update the post-install regression check to enforce the new week-six behavior.
t=root/'test_ingestion.py'
test=t.read_text()
old="assert z['snapshot']['catalogs'][app][g]==[x for x in ids if set(z['history'][x]['current'])&services]"
new="assert z['snapshot']['catalogs'][app][g]==r.engine.permute([x for x in ids if set(z['history'][x]['current'])&services],app,g,6)[0]"
if test.count(old)!=1:raise ValueError('Unexpected week-six test revision')
t.write_text(test.replace(old,new).replace('sixth-week reset','sixth-week shuffle'))

