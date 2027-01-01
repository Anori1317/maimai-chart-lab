"""Re-train the paired selectors on a local group-disjoint dataset."""
from argparse import ArgumentParser
from pathlib import Path
import hashlib
import json
import numpy as np
import torch
import torch.nn.functional as F
from features import features
import models as m

def load_split(folder, stems):
    groups, audio, data = set(), set(), {}
    for split in ('train','check'):
        songs = []
        for f in sorted((folder/split).glob('*.npz')):
            with np.load(f, allow_pickle=False) as song:
                key = str(song['group'].item())
                fingerprint = hashlib.sha256(song['wave'].astype('<f4').tobytes()).digest()
                if not key or key in groups or fingerprint in audio:
                    raise ValueError('One recording per group, without duplicates across splits')
                groups.add(key)
                audio.add(fingerprint)
                x,t,s = features(song, stems)
                ref = np.unique(song['times'].astype(float))
                if not len(ref) or not np.isfinite(ref).all() or ref[0]<0 or ref[-1]>=len(song['wave'])/16000:
                    raise ValueError('Expected finite reference times in seconds within the audio')
                songs.append((x,t,s,ref))
        if not songs:
            raise ValueError('Expected .npz files in train and check')
        data[split] = songs
    return data

def fit(songs, joint=False, epochs=None):
    torch.manual_seed(2901 if joint else 2801)
    model = m.jointnet() if joint else m.net(songs[0][0].shape[1])
    chunk = 256 if joint else 768
    blocks = []
    for x,t,s,ref in songs:
        if joint:
            row = m.inputs(x,t,s,ref)
        else:
            y,_ = m.label(t,s,ref)
            row = np.column_stack((x,y,np.ones(len(x),dtype='f')))
        blocks.append(np.pad(row, ((0,-len(row)%chunk),(0,0))).reshape(-1,chunk,row.shape[1]))
    buf = torch.tensor(np.concatenate(blocks),device=m.device).transpose(1,2).contiguous()
    rounds = epochs or (22 if joint else 26)
    if joint:
        counts = torch.bincount(buf[:,302][buf[:,303]>0].long(),minlength=32).float()
        if counts.sum()==0:
            raise ValueError('No continuous five-slot window')
        w = (counts.mean()/counts.clamp_min(1)).pow(.28).clamp(.52,2)
        for i in range(32):
            if '111' in f'{i:05b}':
                w[i] *= 1.65
        w /= w.mean()
    opt = torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.025 if joint else .015)
    floor = .00016 if joint else .00012
    for epoch in range(rounds):
        torch.manual_seed((2902 if joint else 28010)+epoch)
        opt.param_groups[0]['lr'] = floor + (.002-floor)*.5*(1+np.cos(np.pi*epoch/rounds))
        for ix in torch.randperm(len(buf),device=m.device).split(32 if joint else 24):
            z = buf[ix]
            mask = z[:,-1]
            if joint:
                logits = model(z[:,:301])
                cost = F.cross_entropy(logits[:,:32],z[:,302].long(),weight=w,reduction='none')
                cost += .6*F.binary_cross_entropy_with_logits(logits[:,32],z[:,301],reduction='none')
            else:
                y = z[:,-6:-1]
                h = F.binary_cross_entropy_with_logits(model(z[:,:-6]),y,reduction='none')
                cost = h[:,0]*(1+1.4*y[:,0])*(1+1.6*y[:,1]+.75*y[:,2]+.25*y[:,4])
                for i,weight,scale in [(1,5.,.36),(2,8.,.28),(3,8.,.18),(4,2.,.1)]:
                    cost = cost + scale*(1+weight*y[:,i])*h[:,i]
            loss = (cost*mask).sum()/mask.sum().clamp_min(1)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),2.)
            opt.step()
    return model.eval()

def mute(songs):
    for x,t,s,ref in songs:
        a=x.copy()
        a[:,-36:]=0
        yield a,t,s,ref

def run(folder, stems=False, epochs=None):
    torch.set_num_threads(2)
    torch.backends.cudnn.deterministic=True
    data = load_split(folder, stems)
    base = fit(list(mute(data['train'])) if stems else data['train'],epochs=epochs)
    alt = fit(data['train'],joint=not stems,epochs=epochs)
    scores = [[],[]]
    for x,t,s,ref in data['check']:
        if stems:
            a = x.copy()
            a[:,-36:] = 0
            before = t[m.choose(t,m.predict(base,a)[0],.65)]
            after = t[m.choose(t,m.predict(alt,x)[0],n=len(before))]
        else:
            row = m.prepare(x,t,s,base,alt)
            before = t[row[3]]
            after,_ = m.decode(row,1.5)
        assert len(before)==len(after)
        bpm = s[(t.searchsorted(1000*ref,'right')-1).clip(min=0)]
        spans = list(m.chains(ref,bpm))
        for bag,points in zip(scores,(before,after)):
            z,_,hit = m.assess(ref,points/1000,spans)
            bag.append(dict(n=len(points),ref=len(ref),hit=int(hit.sum()),
                            f1=200*hit.sum()/(len(ref)+len(points)),**z))
    result={}
    for name,bag in zip(('mix','stems' if stems else 'joint'),scores):
        result[name]={k:float(np.mean([r[k] for r in bag])) if k=='f1' else sum(r[k] for r in bag) for k in bag[0]}
    return result

if __name__ == '__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--stems',action='store_true')
    args=parser.parse_args()
    print(json.dumps(run(args.folder,args.stems),indent=2))
