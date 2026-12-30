import csv,json
from pathlib import Path
rows=list(csv.DictReader(open('work/repeat-top.csv',encoding='utf-8-sig')))
names={r['id']:r['folder'][7:] for r in json.loads(Path('work/features/cases.json').read_bytes())}
def fmt(x):
    return round(float(x),5) if x else ''
result=[]
for r in rows:
    target=fmt(r['target'])
    items=[fmt(r[k]) for k in ('music','music_second','music_third')]
    rank=next((i+1 for i,x in enumerate(items) if target and x and abs(x-target)<=.012),None)
    result.append([names[r['id']],r['id'],r['slot'],fmt(r['start']),r['length'],round(float(r['step'])*1000,3),r['options'],target,*items,rank if rank else ('前三未中' if target else '无重复'),fmt(r['music_score']),'提示' if float(r['music_score'])>=.5 else '不提示',fmt(r['meter'])])
assert len(result)==2350 and sum(bool(row[7]) for row in result)==861 and sum(isinstance(row[11],int) for row in result)==741
with open('outputs/四拍重复检索.csv','w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f)
    w.writerow(['曲名','曲号','难度槽','示范起点秒','点数','间隔毫秒','候选数','原谱下一组秒','音乐首选秒','备选二秒','备选三秒','原谱排名','首选分数','0.50门槛','仅拍位首选秒'])
    w.writerows(sorted(result,key=lambda x:(x[1],int(x[2]),x[3])))
print(len(result))
