"""Local metadata only. Never open source links, charts, audio or archives."""
from capture import SITE,SOURCE,NOTICE
import sys,csv,re,unicodedata,hashlib,json,html
from pathlib import Path
from collections import Counter,defaultdict
H=Path(__file__).resolve().parent
ROOT=H.parents[2]
LOCAL=ROOT/'outputs/扩库-01-v2'
SPLIT=H.parents[1]/'protocols/v7-split.json'
GEN={103:'东方',104:'游戏综合',106:'音击与中二',101:'流行与动画',105:'舞萌原创',102:'niconico与VOCALOID'}
QUOTA={100:[4,3,3,2,0,0],250:[35,34,31,29,13,8],500:[48,55,47,44,35,21]}
BAND=re.compile(r'バンド|UNISON SQUARE|Official髭|Mrs\. GREEN|MAN WITH|BUMP OF|MY FIRST STORY|KANA-BOON|King Gnu|ONE OK ROCK|Roselia|Poppin',re.I)
def read(p):return json.loads(p.read_bytes())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def records(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def table(p,rows):
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=[*dict.fromkeys(k for a in rows for k in a),*NOTICE])
        w.writeheader()
        for row in rows:
            w.writerow({k:("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v)
                        for k,v in dict(**row,**NOTICE).items()})

def norm(t):
    s=unicodedata.normalize('NFKC',t or '').casefold().strip()
    return ''.join(c for c in s if c.isalnum()) or s

def groups(rows,blocked,local):
    parent=list(range(len(rows)))
    def root(i):
        while i!=parent[i]:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    keys={}
    for i,r in enumerate(rows):
        for key in [('base',r['id'][2:]),('name',norm(r['title']))]:
            if key[1]:
                j=keys.setdefault(key,i)
                parent[root(i)]=root(j)
    parts=defaultdict(list)
    for i,r in enumerate(rows):parts[root(i)].append(r)
    for values in parts.values():
        group=min(r['id'][2:] for r in values)
        flag=''
        if any(r['id'][2:] in blocked for r in values):flag='sealed'
        elif any(r['id'][2:] in local[0] or norm(r['title']) in local[1] for r in values):flag='stock'
        elif len({r['id'][2:] for r in values})>1:flag='ambiguous_title'
        elif len({norm(r['title']) for r in values})>1:flag='ambiguous_id'
        yield group,flag,values

def clean(r):
    if not (r['category']=='Remote' and r['genreid'] in GEN and r['version'] and
            r['cabinet']==('SD' if r['id'][:2]=='00' else 'DX') and r['id'][:2] in ('00','01')
            and r['audio_listed'] is True and isinstance(r['bpm'],(float,int)) and 0<r['bpm']<=999):
        return 'metadata'
    if any(norm(r[k]) in ('','-','?','unknown','不明') for k in ('title','artist')):return 'unknown'
    if norm(r['title'])==r['slug']:return 'placeholder'
    names={4:'Expert',5:'Master',6:'Re:Master'}
    slots=r['slots']
    if sorted(d['slot'] for d in slots) not in ([4,5],[4,5,6]):return 'missing_slot'
    for d in slots:
        if d['name']!=names[d['slot']] or not re.fullmatch(r'\d{1,2}(?:\.\d+|\+)?',str(d['level'])):return 'level'
        if not 1<=float(str(d['level']).rstrip('+'))<=15:return 'level'
    return ''

def candidates(snap):
    manifest=read(snap/'catalog.json')
    assert digest(snap/'llms-full.txt')==manifest['manifest'] and manifest['page']==SITE+'/charts'
    lock=read(LOCAL/'seal.json')['files']
    for path in [SPLIT,LOCAL/'projects.csv',LOCAL/'songs.csv',LOCAL/'charts.csv']:
        if path!=SPLIT:assert digest(path)==lock[path.relative_to(ROOT).as_posix()]
    stock=records(LOCAL/'projects.csv')
    charts=records(LOCAL/'charts.csv')
    assert len(stock)==89 and len(set(a['group'] for a in stock))==88
    sealed=set(read(SPLIT)['sealed'])
    assert len(sealed)==5
    blocked={i[2:] for i in sealed}
    local=({a['id'][2:] for a in stock},{norm(a['title']) for a in stock if a['title'].strip()})
    raw=manifest['rows']
    index={}
    excluded=[]
    def omit(r,reason,chosen=''):
        excluded.append(dict(id=r['id'] if reason!='sealed' else '',reason=reason,chosen=chosen))
    rows=[]
    for r in raw:
        assert re.fullmatch(r'[0-9]{1,6}',r['slug']) and r['slug']==r['short_id']
        sid=r['slug'].zfill(6)
        assert sid not in index
        index[sid]=r
        r.update(id=sid,link=SITE+'/charts/'+r['slug'])
        if r['genreid']==107 or r['genre']=='宴会場' or any(d['name']=='Utage' for d in r['slots']):
            omit(r,'utage')
        else:rows.append(r)
    assert sealed<=set(index)
    matched=[]
    for a in stock:
        r=index[a['id']]
        slot={d['slot']:str(d['level']) for d in r['slots']}
        prev={int(d['slot']):d['level'] for d in charts if d['id']==a['id'] and d['status']=='ok'}
        matched.append(dict(id=a['id'],group=a['group'],title=a['title'],catalog_title=r['title'],
            artist_equal=int(a['artist']==r['artist']),bpm_equal=int(float(a['bpm'])==r['bpm']),
            type_equal=int(a['format']==r['cabinet']),slots_equal=int(prev==slot),local_version=a['version'],
            catalog_version=r['version'],link=r['link'],status='本地已质检'))
    pool=[]
    for g,flag,variants in groups(rows,blocked,local):
        viable=[]
        for r in variants:
            reason=flag or clean(r)
            if reason:omit(r,reason)
            else:viable.append(r)
        if not viable:continue
        r=min(viable,key=lambda q:(-len(q['slots']),sum('+' in d['level'] for d in q['slots']),q['cabinet']!='DX',q['id']))
        for z in viable:
            if z!=r:omit(z,'same_song',r['id'])
        levels={d['slot']:d['level'] for d in r['slots']}
        pool.append(dict(group='G'+g,id=r['id'],title=r['title'],artist=r['artist'],genre=GEN[r['genreid']],
            gid=r['genreid'],type=r['cabinet'],version=r['version'],bpm=r['bpm'],red=levels[4],purple=levels[5],
            white=levels.get(6,''),missing='无' if 6 in levels else '白谱未列',band=int(bool(BAND.search(r['artist']))),
            variants='|'.join(sorted(q['id'] for q in viable)),link=r['link'],status='目录待取得'))
    assert len(excluded)+len(pool)==len(raw)
    return pool,excluded,matched,manifest['updated']

def bins(x):
    return sum(x['bpm']>=z for z in (120,150,180,200)),sum(int(x['purple'].split('.')[0].strip('+'))>=v for v in (12,13,14))

def screen(chosen,left,excluded):
    # Conservative secondary screen. Near names are review flags, not proof of identical recordings.
    from difflib import SequenceMatcher
    keep=[]
    bucket=defaultdict(list)
    for x in chosen+left:
        title=norm(x['title'])
        block=bucket[norm(x['artist']),x['bpm']]
        other=next((y for y in block if SequenceMatcher(None,title,norm(y['title'])).ratio()>.72
            or (min(len(title),len(norm(y['title'])))>=4 and
            (title.startswith(norm(y['title'])) or norm(y['title']).startswith(title)))),None)
        if other:
            excluded.append(dict(id=x['id'],reason='near_name_review',chosen=other['id']))
        else:
            keep.append(x)
            block.append(x)
    return keep

def choose(pool):
    left=[{k:v for k,v in row.items() if k not in ('target','rank','reason')} for row in pool]
    primary=[]
    for target,quota in QUOTA.items():
        n=Counter()
        speed,level,era=Counter(),Counter(),Counter()
        mix=dict(zip(GEN,quota))
        while sum(n.values())<sum(quota):
            have={r['gid'] for r in left}
            options=[g for g in GEN if g in have and n[g]<mix[g]]
            if not options:break
            g=min(options,key=lambda i:n[i]/mix[i])
            def rank(r):
                b,v=bins(r)
                spread=(speed[b]/[.12,.23,.28,.21,.16][b]+level[v]/[.14,.30,.34,.22][v]+era[r['version']]*2)
                return (not r['white'],spread-6*r['band'],r['id'])
            x=min((r for r in left if r['gid']==g),key=rank)
            n[g]+=1
            b,v=bins(x)
            speed[b]+=1
            level[v]+=1
            era[x['version']]+=1
            primary.append(dict(**x,target=target))
            left.remove(x)
    left.sort(key=lambda r:(list(GEN).index(r['gid']),not r['white'],-r['band'],r['id']))
    for block in (primary,left):
        for i,r in enumerate(block,1):
            r.setdefault('target',0)
            b,v=bins(r)
            r['rank']=i
            r['reason']=' · '.join([r['genre']+'配额','红紫白齐' if r['white'] else '红紫齐',
                ['低于120','120–149','150–179','180–199','200以上'][b]+' BPM',
                '紫'+['低于12','12档','13档','14以上'][v]]+(['乐队署名线索'] if r['band'] else []))
    return primary,left
