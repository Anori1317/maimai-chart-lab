from charts16 import *
import base64,json
PAGE=DEST/'节奏量化试听.html'
def package():
    verify(read(O/'chart-lock.json'));verify(read(O/'events-lock.json'))
    tracks=[]
    hashes={}
    for x in read(O/'summary.json'):
        i=x['id']
        f=DEST/'charts'/f'D16-{i}-A'/'track.mp3'
        pcm=d.ff(['-protocol_whitelist','file','-f','mp3','-i',f,'-ar','44100','-ac','2','-f','s16le','-'])
        check(len(pcm)==44100*4*16,'stereo')
        hashes[i]=hashlib.sha256(pcm).hexdigest()
        peak=np.max(abs(np.frombuffer(pcm,'<i2').astype(float).reshape(800,-1)),axis=1)
        data=read(O/'evidence'/(i+'.json'))
        del data['evidence']
        tracks.append(dict(**x,**{k:v for k,v in data.items() if k!='phrases' and k!='long'},
            groups=data['phrases'],sustains=data['long'],wave=np.rint(peak/max(peak)*100).astype(int).tolist(),
            pcm=base64.b64encode(pcm).decode()))
    template=(H/'studio.html').read_text(encoding='utf-8-sig')
    html=template.replace('/*PACK*/',json.dumps(tracks,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c'))
    if (O/'delivery-lock.json').exists():check(PAGE.read_bytes()==html.encode(),'sealed')
    else:PAGE.write_bytes(html.encode())
    write(O/'pcm.json',hashes)
    print(PAGE,PAGE.stat().st_size)
if __name__=='__main__':package()
