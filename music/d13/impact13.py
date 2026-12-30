"""Only prepare a listening comparison after both timing checks are positive."""
from score13 import *
def eligible():
    q=read(O/'gate.json')
    return q['eligible'] and all(q['tests']['PMD'].values())
def impact():
    check(eligible(),'no real preview')
    verify(read(d.O/'chart-lock.json'));verify(read(d.O/'seal.json'))
    out=[];summary=[]
    for item in read(d.O/'plan.json')['items']:
        i=item['id']
        src=read(d.O/'evidence'/(i+'.json'))
        clusters=d.merge(src['events'])
        check(len(clusters)==len(src['points']),'original mapping')
        rows=[]
        for p,cluster in zip(src['points'],clusters):
            ms=cluster[0]['f']*10
            check(ms==p['frame']*10 and len(cluster)==p['count'],'position')
            lead=''.join(sorted(set(v['src'] for v in cluster if v['f']*10==ms)))
            rows.append(dict(id=i,ms=ms,lead=lead,src=p['src'],button=p['button']))
        time_shift(rows)
        summary.append(dict(id=i,n=len(rows),moved=sum(r['move'] for r in rows),blocked=sum(r['blocked'] for r in rows),
                     min_A=int(min(np.diff([r['ms'] for r in rows]))),min_T=int(min(np.diff([r['T'] for r in rows])))))
        out+=rows
    return out,summary
if __name__=='__main__':
    if eligible():
        a,b=impact()
        write(O/'impact.json',dict(rows=a,summary=b));table(O/'tables/impact.csv',b)
        print('changed',sum(x['moved'] for x in b),'blocked',sum(x['blocked'] for x in b))
    else:print('skip real clips')
