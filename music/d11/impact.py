"""Descriptive, only list actual D10 points that could be filtered. No chart modifications."""
from rule11 import *
def impact():
    check(read(O/'gate.json')['eligible'],'criteria not met')
    verify(read(d.O/'seal.json'));verify(read(d.O/'chart-lock.json'))
    plan=read(d.O/'plan.json')
    verify(plan['hashes'])
    changed=[];summary=[]
    for item in plan['items']:
        x=d.material(item)
        i=item['id'];p=read(d.O/'evidence'/(i+'.json'))
        z=decide(x,d.merge(p['events']))
        check([v['ms'] for v in z]==[v['frame']*10 for v in p['points']],'original times')
        for r,pt in zip(z,p['points']):
            check(r['src']==pt['src'],'source')
            if r['drop']:
                changed.append(dict(id=i,title=item['title'],sec=pt['sec'],original=pt['original'],**r))
        summary.append(dict(id=i,n=len(z),nonpitch=sum('P' not in q['src'] for q in z),flagged=sum(q['drop'] for q in z)))
    return dict(by_song=summary,flagged=changed)
if __name__=='__main__':
    data=impact();write(O/'impact.json',data)
    print(data['by_song'])
    if data['flagged']:table(O/'tables/flagged.csv',data['flagged'])
