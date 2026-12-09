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
p.write_text(s);shutil.copyfile(source/'genre_ingestion.py',root/'genre_ingestion.py');shutil.copyfile(source/'test_ingestion.py',root/'test_ingestion.py')
