from measure import *
from statistics import mean
from itertools import groupby

def summed(data,k):return sum(q[k] for q in data)
def pivot(data,keys):
    groups=defaultdict(list)
    for x in data:groups[tuple(x[k] for k in keys)].append(x)
    return groups.items()
def equal_songs(rr,k):
    songs=[]
    for _,g in pivot(rr,['id']):
        v=[x[k] for x in g if x[k]!=None]
        if v:songs.append(mean(v))
    return mean(songs) if songs else None
def combine(charts):
    rr=[]
    for slot in ['all','5','6']:
        for (mode,method),data in pivot([q for q in charts if slot in ('all',q['slot'])],['mode','method']):
            fields='ref pred hit fp added lost unique_fp duplicates near20 runs passed complete clean extras repairs breaks net gap_break gap_recover'.split()
            a={k:summed(data,k) for k in fields}
            a.update(precision=ratio(a['hit'],a['pred']),recall=ratio(a['hit'],a['ref']),micro_f1=ratio(2*a['hit'],a['pred']+a['ref']),
                pass_rate=ratio(a['passed'],a['runs']),f1=equal_songs(data,'f1'),ap=equal_songs(data,'ap'),ap_all=equal_songs(data,'ap_all'))
            rr.append(dict(slot=slot,mode=mode,method=method,charts=len(data),songs=len(set(x['id'] for x in data)),**a))
    return rr
def strata(points):
    rr=[]
    for slot in ('all','5','6'):
        for field in ('band','stem','M_miss','reason'):
            for (v,),xx in pivot([x for x in points if slot in ('all',x['slot'])],[field]):
                r=dict(slot=slot,field=field,value=v,n=len(xx),songs=len(set(x['id'] for x in xx)))
                for k in ['Mall','M','Dall','D0','Dn','D1','D2','J']:
                    r[k]=summed(xx,k)
                    r[k+'_new']=sum(x[k] and not x['M'] for x in xx)
                r['D1_without_Mall']=sum(x['D1'] and not x['Mall'] for x in xx)
                r['D2_without_Mall']=sum(x['D2'] and not x['Mall'] for x in xx)
                r['D1_without_M']=r['D1_new']
                r['Dn_not_D1']=sum(x['Dn'] and not x['D1'] for x in xx)
                r['D1_not_Dn']=sum(x['D1'] and not x['Dn'] for x in xx)
                r['D2_not_D1']=sum(x['D2'] and not x['D1'] for x in xx)
                r['D1_not_D2']=sum(x['D1'] and not x['D2'] for x in xx)
                rr.append(r)
    return rr
def resources():
    data=[read(f) for f in sorted(O.glob('resource-*.json')) if read(f)['processed']]
    rec=[read(W/(x['id']+'.json')) for x in plan()]
    count=Counter(s for a in data for s in a['processed'])
    check(set(count)==set(x['id'] for x in rec) and set(count.values())=={1},'resource records')
    return dict(**{k:sum(x[k] for x in rec) for k in ('audio_s','network_s','decode_s','wall_s')},
       total_s=summed(data,'total_s'),load_s=summed(data,'load_s'),peak=max(x['peak'] for x in data),
       free=min(x['min_free'] for x in data),disk=sum(x.stat().st_size for x in W.glob('*.npz')),n=len(rec))

def validate(charts,points,runrows,examples,windows):
    check(len(windows)==10 and Counter(x['fold'] for x in windows)=={i:2 for i in range(5)},'folds')
    check(len(charts)==242,'chart count')
    for (s,k),xx in pivot(charts,['id','slot']):
        natural={x['method']:x for x in xx if x['mode']=='natural'}
        check(len(set(x['pred'] for x in xx if x['mode']=='equal'))==1,'equal K')
        base=natural['M']
        check(natural['J']['pred']-base['pred'] in (0,1),'joint budget')
        for x in xx:
            check(x['hit']+x['fp']==x['pred'] and x['unique_fp']+x['duplicates']==x['fp'],'point totals')
            check(x['repairs']-x['breaks']==x['net'],'net')
            if x['mode']=='natural':
                check(x['passed']-base['passed']==x['net'] and x['gap_break']-x['gap_recover']==base['clean']-x['clean'],'run totals')
                t=[r for r in points if r['id']==s and r['slot']==k]
                check(len(t)==x['ref'] and summed(t,x['method'])==x['hit'],'accounting')
    check(len(runrows)==8*sum(x['runs'] for x in charts if x['mode']=='natural' and x['method']=='M'),'runs')
def main():
    a=score()
    validate(*a)
    charts,points,runrows,examples,windows=a
    methods=combine(charts);bands=strata(points)
    tables=dict(charts=charts,points=points,runs=runrows,examples=examples,windows=windows,methods=methods,bands=bands)
    root=O/'tables'
    root.mkdir()
    for name,data in tables.items():
        table(root/(name+'.csv'),data)
    write(O/'resources.json',resources())
    write(O/'results-lock.json',lock([*root.iterdir(),O/'prediction-lock.json',O/'resources.json',H/'measure.py',Path(__file__),
          S/'cases.json',*[R/'work/D03'/(x['id']+'.json') for x in plan()]]))
    print('verified',len(charts),len(points),len(runrows),resources())
if __name__=='__main__':main()
