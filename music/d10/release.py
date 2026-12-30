"""MiaCode warns on a divisor of 160. 125 BPM / 192 keeps exactly 10 ms."""
from detect import *
import build
P=O/'试听工程'
def run():
    verify(read(O/'chart-lock.json'))
    P.mkdir(exist_ok=True);(P/'charts').mkdir(exist_ok=True)
    local=P/'server.mjs'
    if not local.exists():build.shutil.copyfile(build.SERVER,local)
    check(sha(local)==sha(build.SERVER),'MCP')
    build.SERVER=local
    existing=build.mcp([('list_charts',{})])[0]
    res=[];files=[local,Path(__file__)]
    for x in read(O/'plan.json')['items']:
        pr=x['project'];src=O/'charts'/pr;dst=P/'charts'/pr
        txt=(src/'maidata.txt').read_text('utf8').replace('(150){160}','(125){192}').replace('wholebpm=150','wholebpm=125')
        if pr not in existing:build.mcp([('create_chart',dict(project=pr,text=txt,audio=str(src/'track.mp3')))])
        record,syn,bad,counts=build.mcp([(k,dict(project=pr)) for k in ['read_chart','check_syntax','check_playability','chart_statistics']])
        pts=read(O/'evidence'/(x['id']+'.json'))['points']
        check(record['text']==txt and not syn and not bad and counts['5']['tap']==len(pts),'MCP')
        check(sha(dst/'track.mp3')==sha(src/'track.mp3'),'audio')
        res.append(dict(id=x['id'],taps=len(pts),syntax=syn,risks=bad,**build.measure(x,pts,dst,material(x))))
        files.extend([dst/'maidata.txt',dst/'track.mp3'])
    write(O/'release.json',res)
    write(O/'release-lock.json',lock(files+[O/'release.json',O/'chart-lock.json']))
    print(len(res),sum(q['taps'] for q in res))
if __name__=='__main__':run()
