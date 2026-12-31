"""Test whether an independent transaction landmark intersects the new signal."""
from common import *
from blocks import archive
import json
pizza=bytes.fromhex('a1075db55d416d3ca199f55b6084e2115b9345e16c5cf302fc80e9d5fbf5d48d')[::-1]
def ancestry(txs):
    tx=txs[pizza]
    assert tx.height==57043 and len(tx.ins)==131
    assert len(tx.outs)==1 and tx.outs[0][0]==10000*10**8
    supplied=pd.read_csv(data/'anchor-inputs.csv')
    assert set(tx.ins)=={(bytes.fromhex(row.prev_txid)[::-1],row.prev_vout) for row in supplied.itertuples()}
    parents={txid:txs[txid] for txid,_ in tx.ins}
    assert all(tx.pos>0 for tx in parents.values())
    print('Direct coinbase inputs: 0. Distinct parent transactions:',len(parents))
    rewards=[]
    for txid,parent in sorted(parents.items(),key=lambda item:item[1].height):
        coinbases=[txs[x].height for x,v in parent.ins if txs[x].pos==0]
        if not coinbases: continue
        print(parent.height,len(coinbases),len(parent.ins),min(coinbases),max(coinbases))
        for i in coinbases:
            rewards.append(dict(height=i,parent=parent.height,parent_txid=txid[::-1].hex(),only_rewards=len(coinbases)==len(parent.ins),parent_outputs=len(parent.outs),outer_fraction=u[i],dt=dt[i],extra=e[i],lane=lane[i]))
    df=pd.DataFrame(rewards).sort_values('height')
    assert df.height.is_unique
    df.to_csv(out/'pizza_rewards.csv',index=False)
    return df
def compare(I):
    P=np.isin(h,I)
    print('Total rewards',len(I))
    for a,z in [(56000,56943),(50000,54316),(54317,55999),(54000,56943)]:
        m=(h>=a)&(h<=z)
        print(a,z)
        for label,x in [('spend',m&P),('other',m&~P)]:
            i=h[x&(u>.3)]
            score=np.mean(np.cos(2*np.pi*(u[i]-16e6*dt[i]/2**32))) if len(i) else None
            print(label,x.sum(),len(i),score)
def receivers(txs):
    """Coinbases spent by any transaction paying the script that funded all 131 pizza inputs."""
    tx=txs[pizza]
    scripts={txs[x].outs[k][1] for x,k in tx.ins}
    assert len(scripts)==1
    S=scripts.pop()
    payers=[x for x in txs.values() if any(s==S for _,s in x.outs)]
    heights=sorted({txs[x].height for p in payers for x,_ in p.ins if txs[x].pos==0})
    (out/'receiver_rewards.txt').write_text(''.join(f'{i}\n' for i in heights))
    print('Transactions paying the common script',len(payers),'coinbases spent by them',len(heights))
    return heights
def speeds(I):
    """Conditional scan rate for consecutive rewards: counter +1 on a new parent, +1 per 2^32 wrap.

    Rate = ((dExtraNonce-1)*2^32 + nonce) / header interval. Assumes the nonce restarts
    at zero on each new parent and one scan per wrap; hardware and operator are not identified.
    """
    S=set(map(int,I))
    rows=[dict(height=i,seconds=int(dt[i]),extra_step=int(de[i]),nonce=int(n[i]),
               mhs=((de[i]-1)*2**32+n[i])/dt[i]/1e6) for i in sorted(S) if i-1 in S and 1<=de[i]<=64 and dt[i]>0]
    df=pd.DataFrame(rows); df.to_csv(out/'pizza_speeds.csv',index=False)
    print(df.to_string(index=False))
    return df
if __name__=='__main__':
    found,txs=archive()
    I=ancestry(txs).height.to_numpy()
    compare(I)
    speeds(I)
    receivers(txs)
