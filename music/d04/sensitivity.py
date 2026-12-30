"""Post-hoc concentration and matching checks only; no new proposal or threshold."""
from summary import *
def main():
    verify(read(O/'results-lock.json'))
    charts=rows(O/'tables/charts.csv')
    points=rows(O/'tables/points.csv')
    pred=read(W/'proposals.json')
    for r in pred.values():
        check(r['equal']==r['Mbudget'],'K')
    stats=[]
    for sid in sorted(set(x['id'] for x in charts)):
        line={'id':sid}
        for name,subset in [('all',[x for x in points if x['id']==sid]),('primary',[x for x in points if x['id']==sid and x['slot']=='5'])]:
            line[name+'_ref']=len(subset)
            for d in ('D0','D1','D2','J'):
                for b in ('M','Mall'):
                    line[f'{name}_{d}_not_{b}']=sum(x[d]=='1' and x[b]=='0' for x in subset)
        cc=[x for x in charts if x['id']==sid]
        for mode,method in [('equal','D0'),('natural','J')]:
            sub=[x for x in cc if x['mode']==mode and x['method']==method]
            b=[x for x in cc if x['mode']==mode and x['method']=='M']
            line[method+'_dF1']=mean(float(r['f1']) for r in sub)-mean(float(r['f1']) for r in b)
            line[method+'_net']=sum(int(x['net']) for x in sub)
        stats.append(line)
    table(O/'concentration.csv',stats)
    print('extra over all',[(method,sum(x['primary_'+method+'_not_Mall'] for x in stats)) for method in ['D0','D1','D2']])
    print('rank time diffs',[(a,b,sum(not np.array_equal(pack(q['equal'][a])[:,0],pack(q['equal'][b])[:,0]) for q in pred.values())) for a,b in [('Dall','D0'),('D1','Dn')]])
    for method in ['D0','J']:
        a=np.array([r[method+'_dF1'] for r in stats])
        print(method,np.round(100*a,3),'wins ties losses',sum(a>0),sum(a==0),sum(a<0),'leave-one-out range pp',np.round(100*np.array([(a.sum()-v)/9 for v in a])[[a.argmax(),a.argmin()]],3))
    print('raw missing',sum(x['Dall']=='0' for x in points))
    print('no candidate but matchable',sum(x['Mall']=='0' and len(near(float(x['time'])-next(y['start'] for y in plan() if y['id']==x['id']),pack(pred[x['id']+'-'+x['slot']]['natural']['Mall'])))>0 for x in points))
    print('strong D1 changes')
    print([(x['id'],x['slot'],x['time']) for x in points if x['D2']=='1' and x['D1']=='0' and x['reason']=='late_or_early'][:3])
    write(O/'supplement.json',lock([Path(__file__),O/'concentration.csv',O/'results-lock.json',H/'test_d04.py',H/'audit.py']))
if __name__=='__main__':main()
