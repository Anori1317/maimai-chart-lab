"""Check upstream inputs and pin local D06 results."""
from propose import H6, O6, inputs, verify, read, hashes, dump

if __name__ == '__main__':
    inputs()
    for stage in ('oof-lock','valid-lock','prediction-lock'):
        verify(read(O6/(stage+'.json')))
    verify(read(O6/'plan.json')['files'])
    files = [*H6.glob('*.py'), H6/'protocol.md', H6/'README.md', H6.parent/'D06.md',
             *(O6/'tables').glob('*.csv'), *(f for f in O6.glob('*.json') if f.name!='seal.json')]
    seal = O6/'seal.json'
    if seal.exists():
        verify(read(seal))
        if read(seal) != hashes(files):
            raise ValueError('D06 file list changed')
    else:
        dump(seal,hashes(files))
    print('verified',len(files))
