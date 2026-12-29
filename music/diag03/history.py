from base import *
cache=ROOT/'work/features'
frames=ROOT/'work/frames'
out=OUT/'history'
def run():
    data=cases(cache)
    old={ (a['id'],int(a['slot'])):a for a in rows(frames/'frames.csv') if a['input']=='augmented'}
    lookup={a['id']:a for a in rows(A/'projects.csv') if a['policy']=='history_only'}
    guard(set(lookup)==set(FOLD) and len(old)==38,'history')
    seconds=[];cost=[]
    for s,a in lookup.items():
        p=ROOT/a['path']/ 'track.mp3'
        guard(digest(p)==a['track_sha'],'audio drift')
        start=time.perf_counter()
        base=extract.bands(extract.decode(p,16000))
        x=fs.original(base,float(a['bpm']))
        seconds.append(time.perf_counter()-start)
        z=np.load(frames/(s+'-frames.npy'),mmap_mode='r')
        guard(np.allclose(base,np.load(cache/(s+'-base.npy')),rtol=1e-5,atol=1e-6)
              and np.allclose(x,z[:,:x.shape[1]],rtol=1e-5,atol=1e-6),'base '+s)
        cost.append([x.nbytes,z.nbytes])
    print('base',np.mean(seconds),np.mean(cost,0),mem(),peak(),flush=True)
    for r in data:
        s=r['id'];r['times']=np.asarray(r['times']);r['path']=frames/(s+'-frames.npy')
        r['y'],r['mask']=fs.training_mask(r['times'],len(np.load(r['path'],mmap_mode='r')),s)
    for k in range(5):
        path=out/f'retrain{k}.json'
        if path.exists():continue
        train=[r for r in data if FOLD[r['id']] not in (k,(k+1)%5)]
        val=[r for r in data if FOLD[r['id']]==(k+1)%5]
        test=[r for r in data if FOLD[r['id']]==k]
        reserve(1.35)
        start=time.perf_counter()
        clf=fs.train_detector(train)
        scores={r['id']:fs.peaks(clf,r['path']) for r in val+test}
        for r in val:r['peaks']=scores[r['id']]
        th=float(fs.choose(val))
        diff=[];results=[]
        for r in test:
            s=r['id']; slot=r['slot'];a=old[s,slot];p=scores[s]
            q=np.load(frames/f'augmented-{s}-{slot}.npy')
            pred=p[p[:,1]>=th,0];idx,hit=groups.assign(r['times'],pred)
            stats=list(map(int,groups.assess(r['times'],pred,idx)))
            results.append(dict(id=s,slot=slot,hits=int(hit.sum()),pred=len(pred),runs=stats[0],passed=stats[-1],
                exact=np.array_equal(p,q),th_exact=th==float(a['threshold']),peak_count=len(p)))
        res=dict(fold=k,threshold=th,seconds=time.perf_counter()-start,peak_MiB=peak(),free=mem(),results=results)
        dump(path,res);print(k,th,res['seconds'],peak(),sum(x['exact'] for x in results),len(results),flush=True)
        del clf;gc.collect()
    allrows=[r for k in range(5) for r in read(out/f'retrain{k}.json')['results']]
    summary={k:sum(x[k] for x in allrows) for k in ['hits','pred','runs','passed','exact','th_exact']}
    summary.update(f1=f1(summary['hits'],summary['pred'],31327),average_base_sec=np.mean(seconds),
        base_dim=x.shape[1],full_dim=z.shape[1],bytes_per_song=np.mean(cost,0).tolist(),
        free_disk_GiB=shutil.disk_usage(W).free/2**30)
    print(summary);dump(out/'historical.json',summary)
if __name__=='__main__':run()
