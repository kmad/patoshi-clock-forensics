"""Parse the early legacy block archive. Check headers, coinbases and Merkle roots."""
from common import *
from headers import hash256,coin
from struct import unpack_from,unpack
from io import BytesIO
from collections import namedtuple
from decimal import Decimal
Tx=namedtuple('Tx','height pos ins outs')
def take(f,n):
    r=f.read(n)
    if len(r)!=n: raise EOFError()
    return r
def count(f):
    b=take(f,1)[0]
    return b if b<253 else int.from_bytes(take(f,1<<(b-252)),'little')
def script(f):
    return take(f,count(f))
def readblock(i,block,txs):
    f=BytesIO(block)
    f.seek(80)
    ids=[]
    m=count(f)
    assert m==ntx[i] and len(block)==d['size'].iat[i]
    for j in range(m):
        start=f.tell()
        ver=take(f,4)
        ins=[]
        for _ in range(count(f)):
            prev,index=unpack('<32sI',take(f,36))
            sig=script(f)
            take(f,4)
            ins.append((prev,index))
        outs=[(int.from_bytes(take(f,8),'little'),script(f)) for _ in range(count(f))]
        take(f,4)
        raw=block[start:f.tell()]
        txid=hash256(raw)
        ids.append(txid)
        if j==0:
            assert len(ins)==1 and ins[0]==(bytes(32),0xffffffff)
            assert sig.hex()==d.cb_scriptsig.iat[i]
            assert outs[0][1].hex()==d.cb_spk.iat[i] and len(outs)==1
            assert outs[0][0]==int(Decimal(str(d.cb_value.iat[i]))*100000000)
            ins=[]
        assert txid not in txs
        txs[txid]=Tx(i,j,ins,outs)
    assert f.tell()==len(block)
    while len(ids)>1:
        if len(ids)%2: ids.append(ids[-1])
        ids=[hash256(a+b) for a,b in zip(ids[::2],ids[1::2])]
    assert ids[0]==block[36:68],i
def archive():
    buf=(data/'sample.dat').read_bytes()
    raw=(data/'long.bin').read_bytes()
    index={raw[i*80:i*80+80]:i for i in range(70001)}
    found=set(); txs={}; skipped=[]; k=0
    while k+8<=len(buf):
        magic,size=unpack_from('<4sI',buf,k)
        if magic!=bytes.fromhex('f9beb4d9'):
            print('End magic',k,magic);break
        if k+8+size>len(buf):break
        block=buf[k+8:k+8+size];k+=size+8
        if block[:80] not in index:
            skipped.append(hash256(block[:80])[::-1].hex())
            continue
        i=index[block[:80]]
        if i in found: continue
        found.add(i)
        readblock(i,block,txs)
    print('Blocks',len(found),'last',max(found),'missing',len(set(range(max(found)+1))-found),'unmatched',len(skipped),'txs',len(txs),'unused_bytes',len(buf)-k)
    return found,txs
if __name__=='__main__': archive()
