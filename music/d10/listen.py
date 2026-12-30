"""Portable file:// preview. Use the exact decoded project audio, never network."""
from release import P
from detect import *
import base64,json
def pack(x):
    name=x['project']
    p=P/'charts'/name
    ffdata=ff(['-protocol_whitelist','file','-f','mp3','-i',p/'track.mp3','-ar','44100','-ac','2','-f','s16le','-'])
    check(len(ffdata)==44100*16*4,'preview length')
    amp=np.abs(np.frombuffer(ffdata,'<i2').astype('f').reshape(1600,-1))
    wave=np.rint(100*np.sqrt(np.mean(amp**2,axis=1))/32768).astype(int)
    z=read(O/'evidence'/(x['id']+'.json'))
    return dict(id=x['id'],title=x['title'],start=x['start'],wave=wave.tolist(),
        points=z['points'],long=[u for u in z['notes'] if u['long']],path=str(p/'maidata.txt'),
        dir='charts/'+name+'/',pcm=base64.b64encode(ffdata).decode())
def page():
    verify(read(O/'release-lock.json'));verify(read(O/'chart-lock.json'))
    data=[pack(x) for x in read(O/'plan.json')['items']]
    txt=(H10/'player.html').read_text('utf-8-sig')
    check(txt.count('%%DATA%%')==1,'template')
    return txt.replace('%%DATA%%',json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c'))
if __name__=='__main__':
    out=P/'起音试听.html'
    text=page()
    if out.exists() and (O/'seal.json').exists():check(out.read_text('utf8')==text,'sealed')
    else:out.write_bytes(text.encode())
    print(out,out.stat().st_size)
