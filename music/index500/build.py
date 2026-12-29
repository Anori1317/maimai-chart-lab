from select_songs import *
def main(snap,out):
    pool,excluded,matched,stamp=candidates(snap)
    chosen,backup=choose(pool)
    kept=screen(chosen,backup,excluded)
    if len(kept)<len(pool):chosen,backup=choose(kept)
    batches=[]
    total=88
    for target in [100,250,500,0]:
        items=[x for x in (chosen if target else backup) if x['target']==target]
        if target:total+=len(items)
        batches.append(dict(target=target or '替补',stock=88,actual_gap=412,acquired=0,waiting=len(items),
            if_all_pass=total if target else '',remaining_to_target=target-total if target else '',
            all_three=sum(bool(x['white']) for x in items),**{name:sum(x['gid']==g for x in items) for g,name in GEN.items()}))
    html_data=[]
    for v in chosen+backup:
        b,l=bins(v)
        html_data.append(dict(**v,speed=b,level=l))
    page=(H/'page.html').read_text('utf-8-sig').replace('@@DATE@@',html.escape(stamp[:10])).replace(
        '@@DATA@@',json.dumps(html_data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c').replace('>',r'\u003e'))
    out.mkdir()
    for filename,data in [('priority',chosen),('reserves',backup),('excluded',excluded),('matched',matched),('batches',batches)]:
        table(out/(filename+'.csv'),data)
    (out/'index.html').write_text(page,encoding='utf8')
    paths=[snap/'catalog.json',snap/'llms-full.txt',LOCAL/'seal.json',SPLIT,H/'page.html',H/'capture.py',
           H/'select_songs.py',H/'build.py',*sorted(out.glob('*'))]
    with (out/'lock.json').open('x',encoding='utf8') as f:
        json.dump(dict(**NOTICE,updated=stamp,source=SITE+'/llms-full.txt',local=88,needed=412,
            priority=len(chosen),reserves=len(backup),excluded=Counter(a['reason'] for a in excluded),
            hashes={p.resolve().relative_to(ROOT).as_posix():digest(p) for p in paths}),f,indent=2,ensure_ascii=False)
    print(len(chosen),len(backup),total)
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
