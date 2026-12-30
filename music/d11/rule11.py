from signals11 import *
def metrics(x,at):
    def values(z):
        y=z[at-640:at+800].reshape(9,160)
        levels=np.sqrt(np.mean(y.astype(float)**2,axis=1))
        return float(np.median(levels[:3])),float(levels[3:7].max()),float(np.median(levels[6:]))
    base,peak,tail=values(x)
    hf,sharp,_=values(np.diff(x,prepend=x[0]))
    return dict(base=base,peak=peak,tail=tail,hf=hf,sharp=sharp)
def drop(r):
    return ('P' not in r['src'] and r['base']>0 and r['tail']<.55*r['base']
            and r['peak']<=1.2*r['base'] and r['sharp']<=1.35*r['hf'])
def decide(x,clusters):
    out=[]
    for row in clusters:
        f=row[0]['f']
        v=dict(ms=f*10,src=''.join(sorted({e['src'] for e in row})),**metrics(x,(f+400)*160))
        out.append(dict(**v,drop=drop(v)))
    return out
def rank():
    verify(read(O/'plan.json'));verify(read(O/'cache.json'))
    for i in range(8):
        x=np.load(W/f's{i}.npy')
        with np.load(W/f'm{i}.npz') as c:
            events=d.pitch(c['onset'],1)+d.pitch(c['onset2'],2)+d.mix(x)
        write(W/f'pred{i}.json',decide(x,d.merge(events)))
    write(O/'prediction-lock.json',lock([W/f'pred{i}.json' for i in range(8)]+[O/'plan.json',O/'cache.json']))
if __name__=='__main__':rank()
