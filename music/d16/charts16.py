"""Build paired local projects using the isolated MiaCode copy."""
from process16 import *
import build,shutil
DEST=O/'试听工程'
SERVER=DEST/'server.mjs'
build.SERVER=SERVER
def song(x,pts,arm):
    grid=['']*2400
    for p in pts:
        k,r=divmod(p[arm],5)
        check(0<=k<len(grid) and not r and not grid[k],'cell')
        grid[k]=str(p['button'])
    data='\n'.join(','.join(grid[k:k+96])+',' for k in range(0,len(grid),96))
    return ('&title=D16 '+arm+' '+x['title']+'\n&artist=Local audio\n&des=Rhythm timing study\n'
            '&first=2\n&wholebpm=250\n&lv_5=0\n&inote_5=(250){192}\n'+data+'\nE\n')
def runcharts():
    verify(read(O/'events-lock.json'))
    (DEST/'charts').mkdir(exist_ok=True,parents=True)
    src=R/'early/outputs/MiaCode-MCP/server.mjs'
    if not SERVER.exists():shutil.copyfile(src,SERVER)
    check(sha(SERVER)==sha(src),'server')
    exists=build.mcp([('list_charts',{})])[0]
    check(set(exists)<={f'D16-{i}-{a}' for i in IDS for a in 'AQ'},'foreign projects')
    files=[SERVER,O/'events-lock.json',Path(__file__)]
    summary=[]
    for x in plan():
        i=x['id'];a=(x['start']-2)*44100
        raw=audio(x)
        pts=read(O/'evidence'/(i+'.json'))['points']
        clip=W/(i+'.mp3')
        if not clip.exists():
            tmp=clip.with_suffix('.pending.mp3')
            d.ff(['-protocol_whitelist','file','-f','mp3','-i',R/x['path'],'-af',
                f'aresample=44100,atrim=start_sample={a}:end_sample={a+705600},asetpts=PTS-STARTPTS',
                '-map_metadata','-1','-ac','2','-ar','44100','-c:a','libmp3lame','-b:a','320k','-write_xing','1','-y',tmp])
            tmp.rename(clip)
        for arm in 'AQ':
            name=f'D16-{i}-{arm}';dst=DEST/'charts'/name
            chart=song(x,pts,arm)
            if name not in exists:
                build.mcp([('create_chart',dict(project=name,text=chart,audio=str(clip)))])
            check(sha(dst/'track.mp3')==sha(clip),'altered audio')
            project,syntax,risk,stats,analysis=build.mcp([(n,dict(project=name)) for n in
               ['read_chart','check_syntax','check_playability','chart_statistics','analyze_audio']])
            check(project['text']==chart and not syntax and stats['5']['tap']==len(pts),'MiaCode')
            z=build.measure(x,[dict(button=p['button'],sec=2+p[arm]/1000) for p in pts],dst,raw)
            receipt=O/'evidence'/(name+'.json')
            write(receipt,dict(syntax=syntax,risks=risk,stats=stats,analysis=analysis))
            files.extend([dst/'track.mp3',dst/'maidata.txt',receipt])
            summary.append(dict(project=name,count=len(pts),risk=len(risk),sha=sha(clip),
                    min_ms=int(min(np.diff([p[arm] for p in pts]))),**z))
            print(name,len(pts),len(risk),z['head_ms'],z['mid_ms'],z['end_ms'],flush=True)
    f=O/'projects.csv'
    if not f.exists():table(f,summary)
    write(O/'chart-lock.json',lock(files+[f]))
if __name__=='__main__':runcharts()
