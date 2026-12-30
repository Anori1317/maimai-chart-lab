"""Place A in MASTER and Q in Re:MASTER for in-editor comparison."""
from charts16 import *
import subprocess,json
BASE=O/'MiaCode'
def export():
    verify(read(O/'chart-lock.json'));verify(read(O/'events-lock.json'))
    (BASE/'charts').mkdir(exist_ok=True,parents=True)
    build.SERVER=BASE/'server.mjs'
    if not build.SERVER.exists():shutil.copyfile(SERVER,build.SERVER)
    check(sha(build.SERVER)==sha(SERVER),'server')
    seen=set(build.mcp([('list_charts',{})])[0])
    out=[];files=[build.SERVER,H/'read16.mjs',Path(__file__),O/'chart-lock.json']
    for n,x in enumerate(read(O/'summary.json'),1):
        i=x['id'];title=x['title'];project=f'{n:02d}-{i}-'+title.replace(':','_').replace(' ','-')
        dst=BASE/'charts'/project
        pts=read(O/'evidence'/(i+'.json'))['points']
        f=[DEST/'charts'/f'D16-{i}-{arm}' for arm in 'AQ']
        raw=[(p/'maidata.txt').read_text(encoding='utf-8-sig') for p in f]
        text=(f'&title={title} [D16]\n&artist={x["bpm"]:g} BPM\n&des=MASTER A 原始 / ReMASTER Q 量化\n'
              '&first=2\n&wholebpm=250\n&lv_5=0\n&lv_6=0\n'+
              ''.join(f'&inote_{k}='+s.split('&inote_5=')[1] for k,s in enumerate(raw,5)))
        if project not in seen:
            build.mcp([('create_chart',dict(project=project,text=text,audio=str(f[0]/'track.mp3')))])
        details,syntax,risks,stats,analysis=build.mcp([(op,dict(project=project)) for op in
                ['read_chart','check_syntax','check_playability','chart_statistics','analyze_audio']])
        check(details['text']==text and not syntax and not risks,'MCP')
        check(len({sha(p/'track.mp3') for p in f+[dst]})==1,'audio')
        p=dst/'maidata.txt'
        readback=json.loads(subprocess.check_output(['node',H/'read16.mjs',p]))
        errors=[]
        for slot,(arm,arr) in enumerate(zip('AQ',readback),5):
            check(stats[str(slot)]['tap']==len(pts)==len(arr),'size')
            check([k for _,k in arr]==[v['button'] for v in pts],'keys')
            errors.extend(abs(s*1000-2000-v[arm]) for (s,k),v in zip(arr,pts))
        check(max(errors)<1e-6,'timing')
        focus=max(pts,key=lambda v:abs(v['delta']))
        receipt=O/'evidence'/f'pair-{i}.json'
        write(receipt,dict(stats=stats,analysis=analysis,risks=risks,syntax=syntax))
        files.extend([p,dst/'track.mp3',receipt])
        out.append(dict(project=project,n=len(pts),moved=x['moved'],error_ms=max(errors),
                        key=focus['button'],A_ms=focus['A']+2000,Q_ms=focus['Q']+2000,delta=focus['delta']))
        print(i,len(pts),focus['button'],focus['A']+2000,focus['Q']+2000,flush=True)
    if not (O/'pairs.csv').exists():table(O/'pairs.csv',out)
    write(O/'pair-lock.json',lock(files+[O/'pairs.csv']))
if __name__=='__main__':export()

