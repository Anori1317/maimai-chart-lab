from bench13 import *
def time_shift(rows):
    next_t=12020
    for q in reversed(rows):
        want=any(a in q['lead'] for a in 'MD')
        at=q['ms']
        q['move']=int(want and at+10<12000 and at+10<=next_t-30)
        q['T']=at+10*q['move']
        q['blocked']=int(want and not q['move'])
        next_t=q['T']
    check(all(b['T']-a['T']>=30 for a,b in zip(rows,rows[1:])),'spacing')
    return rows
def detect(i):
    x=np.load(W/f's{i}.npy');y=np.load(W/f'drum{i}.npy')
    with np.load(W/f'm{i}.npz') as c:
        a=d.pitch(c['onset'],1)+d.pitch(c['onset2'],2)+d.mix(x)
    drum=[dict(e,src='D') for e in d.mix(y)]
    results=[]
    for name,pool in [('PM',a),('PMD',a+drum)]:
        clusters=d.merge(pool);rows=rule11.decide(x,clusters)
        for r,g in zip(rows,clusters):
            r['lead']=''.join(sorted(set(v['src'] for v in g if v['f']==g[0]['f'])))
            r.update(pool=name,id=i)
        results.extend(time_shift(rows))
    return results
if __name__=='__main__':
    verify(read(O/'plan.json'));verify(read(O/'cache.json'))
    write(W/'predictions.json',[z for i in range(8) for z in detect(i)])
    write(O/'prediction-lock.json',lock([W/'predictions.json',O/'plan.json',O/'cache.json']))
    print('D13 and D14 predictions locked')
