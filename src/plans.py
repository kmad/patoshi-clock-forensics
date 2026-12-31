"""Recreate both frozen sampling frames without loading the native enumerator."""
from common import h, pair, ntx, de, core, dt, e, lopp, d, np

FIVE = (0, 2, 3, 4, 5)
FOUR = (0, 1, 2, 3)

def primary_pool():
    return h[(h>=2000)&(h<16000)&pair&(ntx==1)&(np.roll(ntx,1)==1)&(de>=2)&(de<=40)]

def primary():
    return np.random.default_rng(20090103).choice(primary_pool(),size=256,replace=False)

def replication_pool():
    H=lopp[1:]
    E=np.diff(e[lopp])
    idx=H[(H>=27000)&(H<=32255)&(ntx[H]==1)&core[H]&(dt[H]>=60)&(E>=2)&(E<=80)]
    assert (d.bits.to_numpy()[idx]=='1d00ffff').all()
    return idx

def sample():
    return np.random.default_rng(54316).choice(replication_pool(),384,replace=False)

def jobs(name):
    if name == 'primary':
        return [(int(i),delta,offset,FIVE) for i in primary() for delta,offset in [(-1,-11),(-1,11),(0,0)]]
    if name == 'replication':
        return [(int(i),-1,-11,FOUR) for i in sample()]
    raise ValueError(name)
