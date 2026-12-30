from impact import *
if __name__=='__main__':
    for name in ['plan','cache','prediction-lock']:verify(read(O/(name+'.json')))
    check(impact()==read(O/'impact.json'),'replay')
    files=[*H.glob('*.py'),H/'protocol.md',M/'D11.md',*(O/'tables').glob('*.csv'),
          *(p for p in O.glob('*.json') if p.name!='seal.json')]
    write(O/'seal.json',lock(files));verify(read(O/'seal.json'))
    print('verified',len(files))
