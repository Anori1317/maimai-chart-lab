"""Take only the public catalogue page on stdin. Never fetch a linked resource."""
import sys,re,json,hashlib
from pathlib import Path
from datetime import datetime,timezone
SITE='https://adxdls.saop.cc'
SOURCE='iNote 谱面资源'
NOTICE=dict(credit=SOURCE,url=SITE,license='CC BY 4.0',terms=SITE+'/license',changes='提取目录字段，省略媒体链接，按本地分组筛选')
def extract(html):
    # Next.js Flight chunks are literals, not executable input.
    blocks=re.findall(r'self\.__next_f\.push\((\[1,"(?:\\.|[^"\\])*"\])\)',html)
    data=''.join(json.loads(q)[1] for q in blocks)
    key='"entries":['
    assert data.count(key)==1
    rows,_=json.JSONDecoder().raw_decode(data,data.index(key)+len(key)-1)
    clean=[]
    for x in rows:
        rec={k:x.get(k) for k in ('slug','title','artist','version','genre','genreid','cabinet','short_id','bpm','category')}
        rec['audio_listed']=x.get('assets',{}).get('has_audio')
        rec['slots']=[{k:d.get(k) for k in ('slot','name','level','designer')} for d in x.get('difficulties',[]) if d.get('slot') in (4,5,6)]
        clean.append(rec)
    return clean

def main():
    path=Path(sys.argv[1])
    manifest=(path/'llms-full.txt').read_text('utf-8-sig')
    html=sys.stdin.buffer.read().decode('utf-8-sig')
    rows=extract(html)
    total,updated=re.search(r'Total: (\d+) charts,.*?Last updated ([^ ]+)\. Each',manifest).groups()
    urls=re.findall(r'https://adxdls\.saop\.cc/charts/([^\s]+)',manifest)
    assert len(rows)==len(urls)==int(total) and sorted(urls)==sorted(x['slug'] for x in rows)
    obj=dict(**NOTICE,updated=updated,captured=datetime.now(timezone.utc).isoformat(),page=SITE+'/charts',
             manifest=hashlib.sha256((path/'llms-full.txt').read_bytes()).hexdigest(),rows=rows)
    with (path/'catalog.json').open('x',encoding='utf8') as f:json.dump(obj,f,ensure_ascii=False)
    print(updated,len(rows))
if __name__=='__main__':main()
