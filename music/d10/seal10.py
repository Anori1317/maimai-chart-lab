from detect import *
from release import P
if __name__=='__main__':
    for k in ['chart-lock','release-lock']:verify(read(O/(k+'.json')))
    verify(read(O/'plan.json')['hashes'])
    files=[*H10.glob('*.py'),*H10.glob('*.md'),H10/'parse10.mjs',H10/'browser.cjs',H10/'player.html',M/'D10.md',
           W/'probe.npz',O/'probe.json',O/'chart-lock.json',O/'release-lock.json',P/'起音试听.html']
    write(O/'seal.json',lock(files));verify(read(O/'seal.json'));print('verified',len(files))
