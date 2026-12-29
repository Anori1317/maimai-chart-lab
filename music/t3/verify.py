from score import *
from groups import assess

def table(file):
    with (DEST/file).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def independent(t,b):
    ix,h=assign(t,b)
    return int(h.sum()),int(assess(t,b,ix)[-1])

def labels(rows):
    for k in range(5):
        y=[]
        sources=set()
        for r in sorted(outer(rows,k)[0],key=lambda a:FOLD[a['id']]):
            assert FOLD[r['id']] not in (k,(k+1)%5)
            b,w,_=load(k,'B',r)
            t=r['times']
            a,c=independent(t,b)
            for s in w[:,2]:
                h,p=independent(t,np.insert(b,b.searchsorted(s),s))
                y.append((h>a,p>c))
                if p>c:
                    sources.add(r['id'])
        for m,v in zip('AB',np.array(y).T):
            np.testing.assert_array_equal(v,np.load(JOB/f'{m}{k}/train-labels.npy'))
        assert sorted(sources)==read(JOB/f'B{k}/info.json')['positive_ids']
        print('labels',k,len(y),len(sources),flush=True)

def ranking(opts):
    summary=read(DEST/'metrics.json')
    diff=defaultdict(list)
    for line in table('ap.csv'):
        label,sid=line['target'],line['id']
        part=[x for x in opts if sid=='pool' or x['id']==sid]
        y=np.array([int(x[label]) for x in part])
        assert y.sum()==int(line['pos'])
        if not y.any():
            assert not line['A'] and not line['B']
            continue
        for m in 'AB':
            s=np.array([float(x[m]) for x in part])
            ix=np.argsort(-s)
            ends=np.flatnonzero(np.r_[np.diff(s[ix])!=0,True])
            tp=y[ix].cumsum()[ends]
            ap=np.diff(np.r_[0,tp])@(tp/(1+ends))/sum(y)
            assert abs(ap-float(line[m]))<1e-12
        if sid!='pool':
            diff[label].append(float(line['B'])-float(line['A']))
    for label,d in diff.items():
        sample=np.random.default_rng(704).choice(d,size=(5000,len(d))).mean(axis=1)
        np.testing.assert_allclose(np.percentile(sample,[2.5,97.5]),[summary[label][key] for key in ('low','high')])

def stress(rows,opts,policies):
    tab={(x['mode'],x['method']):x for x in table('results.csv')}
    bytag=defaultdict(list)
    for x in opts:
        bytag[x['id']+'-'+x['slot']].append(x)
    for k in [0,1,5,10]:
        mode='top'+str(k) if k else 'main'
        groups=table(mode+'-groups.csv' if k else 'main/groups.csv')
        for m in 'AB':
            hits=passed=n=0
            for r in rows:
                i=FOLD[r['id']]
                b,w,_=load(i,'B',r)
                ordered=sorted(bytag[r['tag']],key=lambda x:(-float(x[m]),float(x['sec'])))
                np.testing.assert_array_equal(sorted(float(x['sec']) for x in ordered),w[:,2])
                selected=ordered[:k] if k else [x for x in ordered if float(x[m])>policies[m+str(i)]['cut']]
                n+=len(selected)
                h,p=independent(r['times'],np.sort(np.r_[b,[float(x['sec']) for x in selected]]))
                hits+=h
                passed+=p
            q=tab[mode,m]
            assert (hits,passed,n)==tuple(int(q[a]) for a in ['hits','passed','added'])
            assert abs(float(q['f1'])-2*hits/(34703+n+31327))<1e-12
            assert sum(a[m]>a['M3'] for a in groups)==int(q['fixed'])
            assert sum(a[m]<a['M3'] for a in groups)==int(q['broken'])
            assert sum(int(a[m+'_gap'])-int(a['M3_gap']) for a in groups)==int(q['gap_added'])
            assert sum(a['M3_gap']=='0' and int(a[m+'_gap'])>0 for a in groups)==int(q['dirty_new'])
        if k==5:
            d=Counter()
            for g in groups:
                d[g['id']]+=int(g['B'])-int(g['A'])
            print('top5 songs B vs A',Counter(np.sign(d[s]) for s in FOLD))

if __name__=='__main__':
    rows,policies=sealed()
    compare_hashes(WORK.parent,read(JOB/'score-lock.json'))
    opts=table('options.csv')
    ranking(opts)
    stress(rows,opts,policies)
    labels(rows)
    print('OK')
