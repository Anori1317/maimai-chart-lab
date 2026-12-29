from select_songs import *
import tempfile,subprocess
def verify(snap,out):
    lock=read(out/'lock.json')
    for path,h in lock['hashes'].items():assert digest(ROOT/path)==h
    a,b,e,m=[records(out/(n+'.csv')) for n in ('priority','reserves','excluded','matched')]
    src=read(snap/'catalog.json')['rows']
    assert len(a)+len(b)+len(e)==len(src)
    assert len(m)==89 and len({v['group'] for v in m})==88
    assert all(all(int(x[k]) for k in ['artist_equal','bpm_equal','type_equal','slots_equal']) for x in m)
    blocked={v['id'][2:] for v in m}|{v[2:] for v in read(SPLIT)['sealed']}
    original={x['short_id'].zfill(6):x for x in src}
    assert len({x['id'] for x in a+b+e if x['id']})==len(src)-5
    assert len({x['group'] for x in a+b})==len(a+b)
    assert len({norm(x['title'].lstrip("'")) for x in a+b})==len(a+b)
    for q in a+b:
        r=original[q['id']]
        assert q['id'][2:] not in blocked and r['genreid'] in GEN and r['cabinet'] in ('SD','DX')
        assert q['link']==SITE+'/charts/'+r['slug'] and q['credit']==SOURCE
        assert q['url']==SITE and q['license']=='CC BY 4.0'
        levels={v['slot']:v['level'] for v in r['slots']}
        assert [levels[4],levels[5],levels.get(6,'')]==[q['red'],q['purple'],q['white']]
        assert q['status']=='目录待取得'
    assert sum(v['reason']=='sealed' for v in e)==5
    if len(a)==412:
        for k in QUOTA:
            assert Counter(int(v['gid']) for v in a if int(v['target'])==k)==Counter(dict(zip(GEN,QUOTA[k])))
    assert all(q['rank']==str(i) for i,q in enumerate(a,1))
    with tempfile.TemporaryDirectory() as tmp:
        text=(out/'index.html').read_text('utf8')
        assert not re.search(r'<(?:img|audio|video|iframe|link)\b|<script[^>]*src=',text)
        script=text.split('<script>')[-1].split('</script>')[0]
        p=Path(tmp)/'check.js'
        p.write_text(script,encoding='utf8')
        subprocess.run(['node','--check',p],check=True)
    print(len(a),len(b),Counter(x['reason'] for x in e),'OK')

def browser(out):
    # Only exercise local filters. No source link is followed.
    text=(out/'index.html').read_text('utf8')
    test="""<script>
    function check(ok){if(!ok)throw Error('failed')}
    check(by('body').rows.length===12);
    by('tabs').children[3].click();check(by('body').rows.length===40);
    by('next').click();check(by('body').rows[0].cells[0].firstChild.nodeValue==='41');
    by('search').value=all[0].id;by('search').oninput();check(by('body').rows.length===1);
    by('clear').click();by('white').value='yes';by('white').oninput();
    check(by('status').textContent.includes('156 个'));
    by('clear').click();by('style').value='东方';by('style').oninput();
    check(by('status').textContent.includes('87 个'));
    by('clear').click();by('tabs').children[4].click();check(by('status').textContent.includes('1206 个'));
    document.body.replaceChildren('PASS_LOCAL_INDEX');document.body.style.background='rgb(12,180,86)'
    </script>"""
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'test.html'
        f.write_text(text.replace('</body>',test+'</body>'),encoding='utf8')
        exe='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
        cmd=[exe,'--headless=new','--no-first-run','--disable-background-networking','--disable-sync',
             '--disable-extensions','--disable-gpu','--host-resolver-rules=MAP * ~NOTFOUND',
             '--user-data-dir='+str(Path(d)/'profile'),'--screenshot='+str(Path(d)/'result.png'),'--window-size=510,170',f.as_uri()]
        v=subprocess.run(cmd,capture_output=True,timeout=35)
        result=Path(d)/'result.png'
        import time
        for _ in range(55):
            if result.exists():break
            time.sleep(.15)
        time.sleep(1)
        assert result.exists(),(v.returncode,v.stderr[-260:],v.stdout[-100:])
        (out/'browser-test.png').write_bytes(result.read_bytes())
        print('browser screenshot ready')

if __name__=='__main__':
    verify(Path(sys.argv[1]),Path(sys.argv[2]))
    if '--browser' in sys.argv:browser(Path(sys.argv[2]))
