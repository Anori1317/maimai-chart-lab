"""Final offline controls: no media files written."""
from inventory import *
from html.parser import HTMLParser

class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags=Counter()
    def handle_starttag(self,tag,attrs):
        self.tags[tag]+=1
        assert tag not in ('img','script','link','iframe','audio','video')
        assert not any(k in ('href','src') for k,v in attrs)

def control():
    # Random filtered noise bursts through a local MP3 encode/decode pipe.
    rng=np.random.default_rng(5001)
    noise=rng.normal(0,.1,16*16000)
    x=noise*np.repeat(rng.uniform(.02,1,160),1600)
    enc=cli(['ffmpeg','-nostdin','-v','error','-f','s16le','-ar','16000','-ac','1','-i','pipe:0',
             '-c:a','libmp3lame','-b:a','64k','-f','mp3','pipe:1'],input=(x*32767).astype('<i2').tobytes())
    raw=cli(['ffmpeg','-nostdin','-v','error','-f','mp3','-i','pipe:0','-f','s16le','pipe:1'],input=enc)
    _,u=signal(x.astype('f'))
    _,v=signal(np.frombuffer(raw,'<i2').astype('f')/32768)
    n=next_fast_len(2*max(len(u),len(v)))
    score,lag=similarity(vector(u,n),vector(v,n),n)
    assert score>=.65
    print('MP3 positive control',round(score,4),lag)

def main():
    check()
    for path,h in read(OUT/'delivery.json').items():assert sha(path)==h
    for path,h in read(OUT/'seal.json')['files'].items():assert sha(path)==h
    page=Page()
    page.feed((OUT/'index.html').read_text('utf8'))
    page.close()
    assert page.tags['tr']==90 and page.tags['section']==11
    with (OUT/'distribution.csv').open(encoding='utf-8-sig') as f:
        counts=Counter()
        for a in csv.DictReader(f):counts[a['metric']]+=int(a['n'])
    assert list(counts.values())==[88,88,89,35587,89,54767,15,8828,89,193]
    control()
    print('sealed inventory and offline page OK')

if __name__=='__main__':main()
