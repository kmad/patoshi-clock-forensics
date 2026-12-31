from replay import *

def sample():
    H=lopp[1:]
    E=np.diff(e[lopp])
    idx=H[(H>=27000)&(H<=32255)&(ntx[H]==1)&core[H]&(dt[H]>=60)&(E>=2)&(E<=80)]
    assert (d.bits.to_numpy()[idx]=='1d00ffff').all()
    return np.random.default_rng(54316).choice(idx,384,replace=False)
if __name__=='__main__':
    test()
    run('replication',[(int(i),-1,-11,(0,1,2,3)) for i in sample()],threads=2)
