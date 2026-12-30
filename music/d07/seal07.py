from run07 import H,O,check,verify,read,dump,hashes
if __name__=='__main__':
    check()
    for name in ['oof','valid']:
        verify(read(O/(name+'-lock.json')))
    files=[*H.glob('*.py'),H/'protocol.md',H.parent/'D07.md',*(O/'tables').glob('*.csv'),
           *(p for p in O.glob('*.json') if p.name!='seal.json')]
    dump(O/'seal.json',hashes(files))
    verify(read(O/'seal.json'))
    print('verified',len(files))
