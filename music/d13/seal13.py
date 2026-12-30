from compare13 import *
if __name__=='__main__':
    locked()
    verify(read(O/'charts-lock.json'))
    files=[*H.glob('*.py'),H/'README.md',H/'protocol.md',H/'switch.cjs',M/'D13.md',M/'D14.md',PAGE]
    for folder in [O,Z]:
        files.extend((folder/'tables').glob('*.csv'))
        files.extend(p for p in folder.glob('*.json') if p.name!='seal.json')
    write(O/'seal.json',lock(files))
    verify(read(O/'seal.json'))
    write(Z/'seal.json',lock([O/'seal.json',M/'D14.md',Z/'gate.json',*(Z/'tables').glob('*.csv')]))
    verify(read(Z/'seal.json'))
    print('verified',len(files))
