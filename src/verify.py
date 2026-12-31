"""Audit archive integrity, Bitcoin header rules and all single-transaction coinbases."""
import json
from hashlib import sha256
from struct import unpack
from common import *
from headers import hash256,make,scriptnum,push,coin
checkpoints={
 478558:'0000000000000000011865af4122fe3b144e2cbeea86142e8ff2fb4107352d43',
 0:'000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f',
 11111:'0000000069e244f73d78e8fd29ba2fd2ed618bd6fa2ee92559f542fdb26e7c1d',
 33333:'000000002dd5588a74784eaa7ab0507a18ad16a236e7b1ce69f00d7ddfb5d0a6',
 74000:'0000000000573993a3c9e41ce34471c079dcf5f52a0e824a81e7f953b8661a20',
 105000:'00000000000291ce28027faea320c8d2b054b2e0fe44a773f3eefb151d6bdc97',
 295000:'00000000000000004d9b4ef50f0f9d686fd69db2e03af35a100370c64632a983'}
def compact(x):
    sz=(x.bit_length()+7)//8
    m=x>>8*(sz-3)
    if m>=0x800000:
        m>>=8
        sz+=1
    return (sz<<24)|m
def audit():
    raw=(data/'long.bin').read_bytes()
    short=(data/'headers.bin').read_bytes()
    assert len(raw)==80*478600 and len(short)==4000000 and raw.startswith(short)
    # This archive takes the BCH branch at 478559. Use only common history.
    raw=raw[:478559*80]
    assert np.array_equal(h,np.arange(len(d))) and len(h)==70001
    assert sha256(json.dumps(lopp.tolist(),separators=(',',':')).encode()).hexdigest()=='33c9927845ccd3016fb37bc2b860cfe7a3fea22522c67649d72c6dc50e9ae8e1'
    prev=bytes(32)
    target=limit=0xffff<<208
    times=[]
    checked=0
    for i in range(len(raw)//80):
        buf=raw[i*80:(i+1)*80]
        stamp,bits,nonce=unpack('<III',buf[68:])
        if i%2016==0 and i:
            period=14*86400
            real=max(period//4,min(4*period,times[-1]-times[-2016]))
            target=min(limit,target*real//period)
        assert compact(target)==bits,i
        target=(bits&0x7fffff)<<((bits>>24)-3)*8
        if i: assert stamp>sorted(times[-11:])[min(i,11)//2],i
        times.append(stamp)
        assert prev==buf[4:36],i
        prev=hash256(buf)
        assert int.from_bytes(prev,'little')<=target,i
        if i in checkpoints: assert checkpoints[i]==prev[::-1].hex()
        if i<len(h):
            assert d.hash.iat[i]==prev[::-1].hex()
            assert stamp==t[i] and nonce==n[i] and bits==int(d.bits.iat[i],16)
            assert int.from_bytes(buf[:4],'little')==d.version.iat[i]
            assert bytes.fromhex(d.cb_scriptsig.iat[i]).startswith(push(scriptnum(bits))+push(scriptnum(int(e[i])))),i
            if ntx[i]==1:
                assert make(i)==buf and d['size'].iat[i]==81+len(coin(i)),i
                checked+=1
    print(f'Checked {len(times):,} linked PoW headers, {len(times)//2016} retargets, {len(short)//80:,} duplicate headers, {len(h):,} rows and {checked:,} single-transaction blocks.')
    print('Last hash',prev[::-1].hex())
if __name__=='__main__': audit()
