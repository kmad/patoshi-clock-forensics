"""Enumerate historical header alternatives. All SHA256d work is local and offline."""
from common import *
from headers import make,validate,hash256
from ctypes import CDLL, c_char_p, c_uint32, POINTER
import time, json, sys, os
from concurrent.futures import ThreadPoolExecutor
lib=CDLL(str(root/'historical.so'))
lib.examine.argtypes=(c_char_p,c_uint32,c_uint32,POINTER(c_uint32))
target=0xffff<<208
def examine(header,lo,hi):
    buf=(c_uint32*32)()
    hits=lib.examine(header,lo,hi,buf)
    assert hits>=0,hits
    return [k for k in buf[:hits] if int.from_bytes(hash256(header[:76]+k.to_bytes(4,'big')),'little')<=target]
def primary():
    eligible=h[(h>=2000)&(h<16000)&pair&(ntx==1)&(np.roll(ntx,1)==1)&(de>=2)&(de<=40)]
    return np.random.default_rng(20090103).choice(eligible,size=256,replace=False)
def test():
    for i in np.linspace(1,18000,100,dtype=int):
        header=data.joinpath('headers.bin').read_bytes()[i*80:i*80+80]
        j=int(inner[i])
        assert examine(header,j-10,j+10)==[j], i
    tt=time.monotonic()
    print('Known-header tests passed.',examine(make(3),0,W//5), 'MHz',W/5/(time.monotonic()-tt)/1e6)
def task(i,delta,offset,lanes=(0,2,3,4,5)):
    header=make(i,delta,offset)
    if delta==offset==0: validate(i,header)
    hits=[k for j in lanes for k in examine(header,j*W,(j+1)*W)]
    if delta==offset==0: assert int(inner[i]) in hits, i
    return dict(height=int(i),delta=delta,offset=offset,lanes=lanes,hits=hits)
def run(name,jobs,threads=5):
    path=out/(name+'.jsonl')
    seen=set()
    if path.exists():
        for line in path.read_text().splitlines():
            x=json.loads(line)
            seen.add((x['height'],x['delta'],x['offset']))
    todo=[j for j in jobs if j[:3] not in seen]
    print('Remaining',len(todo),'of',len(jobs),flush=True)
    start=time.monotonic()
    with path.open('a') as f, ThreadPoolExecutor(threads) as pool:
        for k,x in enumerate(pool.map(lambda j:task(*j),todo),1):
            print(json.dumps(x),file=f,flush=True)
            if k==1 or k%12==0: print(k,round(time.monotonic()-start,2),flush=True)
if __name__=='__main__':
    test()
    if 'primary' in sys.argv:
        run('primary',[(int(i),delta,offset) for i in primary() for delta,offset in [(-1,-11),(-1,11),(0,0)]])
