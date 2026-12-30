from detect import *
from scipy.signal import correlate
import shutil,json,collections
SERVER=O/'server.mjs'
def mcp(queries):
    requests=[dict(jsonrpc='2.0',id=i+1,method='tools/call',params=dict(name=n,arguments=a)) for i,(n,a) in enumerate(queries)]
    data=''.join(json.dumps(q,ensure_ascii=False)+'\n' for q in requests).encode()
    out=subprocess.run(['node',SERVER],input=data,stdout=subprocess.PIPE,check=True,timeout=60).stdout
    res=[json.loads(z)['result'] for z in out.splitlines()]
    check(len(res)==len(requests) and all(not z.get('isError') for z in res),str([z for z in res if z.get('isError')])[:300])
    return [json.loads(z['content'][0]['text']) for z in res]

def chart(x,points):
    grid=['']*1200
    for p in points:grid[p['frame']]=str(p['button'])
    lines=[','.join(grid[k:k+80])+',' for k in range(0,1200,80)]
    return ('&title=D10 '+x['title']+'\n&artist=Local audio\n&des=D10 Onset Study\n&first=2\n'
            '&wholebpm=150\n&lv_5=0\n&inote_5=(150){160}\n'+'\n'.join(lines)+'\nE\n')

def measure(x,points,target,original):
    raw=subprocess.check_output(['node',H10/'parse10.mjs',target/'maidata.txt'])
    arr=json.loads(raw)
    check(len(arr)==len(points)>0 and [b for s,b in arr]==[p['button'] for p in points],'key/count')
    err=max(abs(s-p['sec']) for (s,_),p in zip(arr,points))*1000
    check(err<=1,'timeline')
    out=mono(target/'track.mp3')
    ref=original[32000:288000]
    check(len(out)==len(ref)==256000,'duration')
    lags=[];rho=[]
    for sec in [.1,7.5,14.9]:
        a=round(sec*16000)
        y=ref[a:a+16000]
        z=out[a-1280:a+17280]
        lag=int(np.argmax(correlate(z,y,mode='valid',method='fft')))
        lags.append((lag-1280)/16)
        rho.append(float(np.corrcoef(y,z[lag:lag+16000])[0,1]))
    check(max(map(abs,lags))<=1 and min(rho)>.90,'audio sync '+str(lags))
    return dict(error_ms=err,head_ms=lags[0],mid_ms=lags[1],end_ms=lags[2],min_corr=min(rho))

def build():
    O.mkdir(exist_ok=True);W.mkdir(exist_ok=True)
    plan=freeze()
    src=R/'early/outputs/MiaCode-MCP/server.mjs'
    if not SERVER.exists():shutil.copyfile(src,SERVER)
    check(sha(SERVER)==sha(src),'MCP')
    (O/'charts').mkdir(exist_ok=True)
    (O/'evidence').mkdir(exist_ok=True)
    existing=mcp([('list_charts',{})])[0]
    check(set(existing)<={x['project'] for x in plan},'unexpected project')
    summary=[];allfiles=[]
    for x in plan:
        i=x['id'];pr=x['project'];dst=O/'charts'/pr
        audio=material(x)
        points,notes,events=detect(x,audio)
        txt=chart(x,points)
        clip=W/(i+'.mp3')
        if not clip.exists():
            tmp=clip.with_suffix('.pending.mp3')
            ff(['-protocol_whitelist','file','-f','mp3','-i',R/x['path'],'-af',
                'aresample=44100,atrim=start_sample='+str((x['start']-2)*44100)+':end_sample='+str((x['start']+14)*44100)+',asetpts=PTS-STARTPTS',
                '-map_metadata','-1','-ac','2','-ar','44100','-c:a','libmp3lame','-b:a','320k','-write_xing','1','-y',tmp])
            tmp.rename(clip)
        if pr not in existing:
            mcp([('create_chart',dict(project=pr,text=txt,audio=str(clip)))])
        check(sha(dst/'track.mp3')==sha(clip),'clip changed')
        details,syntax,risks,stats,an=mcp([(n,dict(project=pr)) for n in
          ['read_chart','check_syntax','check_playability','chart_statistics','analyze_audio']])
        check(details['text']==txt and not syntax and not risks and stats['5']['tap']==len(points),'MCP check')
        aligned=measure(x,points,dst,audio)
        receipt=O/'evidence'/(i+'.json')
        write(receipt,dict(points=points,notes=notes,events=events,syntax=syntax,risks=risks,counts=stats,analysis=an))
        allfiles.extend([dst/'track.mp3',dst/'maidata.txt',receipt])
        d=np.diff([p['frame'] for p in points])
        c=collections.Counter(e['src'] for e in events)
        counts=np.bincount([p['frame']//100 for p in points],minlength=12)
        summary.append(dict(id=i,title=x['title'],start=x['start'],P=c['P'],M=c['M'],D=c['D'],
             raw=len(events),merged=len(events)-len(points),taps=len(points),per_s=round(len(points)/12,3),
             max_bin=int(max(counts)),bins='|'.join(map(str,counts)),min_ms=int(10*d.min()),lt40=int((d<4).sum()),
             lt80=int((d<8).sum()),single=sum(len(p['src'])==1 for p in points),weak=sum(p['weak'] for p in points),
             transient_only=sum('P' not in p['src'] for p in points),long=sum(n['long'] for n in notes),**aligned))
        print(i,len(points),aligned['head_ms'],aligned['mid_ms'],aligned['end_ms'],flush=True)
    write(O/'summary.json',summary)
    if not (O/'summary.csv').exists():table(O/'summary.csv',summary)
    write(O/'chart-lock.json',lock([O/'plan.json',SERVER,O/'summary.json',O/'summary.csv',*allfiles]))
if __name__=='__main__':build()
