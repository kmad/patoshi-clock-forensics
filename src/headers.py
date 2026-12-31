"""Rebuild early single-transaction blocks from the archived coinbase fields."""
from hashlib import sha256
from struct import pack
from common import d, t, n, e, ntx, h, data
def hash256(x):
    return sha256(sha256(x).digest()).digest()
def scriptnum(k):
    return k.to_bytes((k.bit_length()+8)//8,'little')
def push(x):
    assert len(x)<253
    return bytes([len(x)])+x
def coin(i,delta=0):
    script=bytes.fromhex(d.cb_scriptsig.iat[i])
    if delta:
        assert script[5:]==push(scriptnum(int(e[i])))
        script=script[:5]+push(scriptnum(int(e[i])+delta))
    pub=bytes.fromhex(d.cb_spk.iat[i])
    return pack('<iB',1,1)+bytes(32)+bytes.fromhex('ffffffff')+push(script)+bytes.fromhex('ffffffff01')+pack('<Q',5_000_000_000)+push(pub)+bytes(4)
def make(i,delta=0,offset=0):
    assert ntx[i]==1
    return (pack('<i',int(d.version.iat[i]))+(bytes.fromhex(d.hash.iat[i-1])[::-1] if i else bytes(32))
            +hash256(coin(i,delta))+pack('<III',int(t[i])+offset,int(d.bits.iat[i],16),int(n[i])))
def validate(i,header):
    assert hash256(header)[::-1].hex()==d.hash.iat[i], i
    return header
if __name__=='__main__':
    print(sum(bool(validate(i,make(i))) for i in h[ntx==1]))
