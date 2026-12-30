from make12 import *
if __name__=='__main__':
    d.check(PAGE.read_text('utf8')==make(),'review replay')
    files=[*H12.glob('*.py'),H12/'panel.html',H12/'review.js',H12/'test12.cjs',H12.parent/'D12.md',PAGE,d.R/'outputs/D11/seal.json']
    d.write(O/'seal.json',d.lock(files));d.verify(d.read(O/'seal.json'))
    print('verified',len(files))
