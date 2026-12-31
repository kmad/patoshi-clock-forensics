"""Verify replay records and compute prespecified paired tests. No native code.

This verifies inclusion of each hit and every known winning nonce. Absence of
unreported hits requires repeating the full search (see replay.py).
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import math

from common import W, d, data, e, inner, t, n, lane, lopp, out, np, pd, stats
from headers import hash256, make, coin
from plans import FIVE, primary_pool, replication_pool, jobs

LIMIT = 0xffff << 208
P = (LIMIT+1) / 2**256

def signflip(values):
    """P(sum >= observed), independently swapping the two arms per pair.

    Each nonzero absolute weight is kept or subtracted. Integers throughout
    until the final division. Ties have no effect on this probability.
    """
    weights=[abs(int(v)) for v in values if v]
    excess=sum(int(v) for v in values)
    # For a subset of switches K, the statistic is sum(weights) - 2*sum(K).
    cap=(sum(weights)-excess)//2
    a=[1]+[0]*cap
    for w in weights:
        for s in range(cap,w-1,-1):
            a[s]+=a[s-w]
    return dict(favorable=sum(a),possible=2**len(weights),p=sum(a)/2**len(weights))

def contrast(a,b,width):
    """a = hypothesized searched space. b = equal-sized control space."""
    a=np.asarray(a,dtype=int);b=np.asarray(b,dtype=int)
    diff=b-a
    x=int(a.sum());y=int(b.sum())
    fav=int((diff>0).sum());unfav=int((diff<0).sum())
    expected=width*len(diff)*P
    # For context only, an independent-Poisson rate ratio and exact CI
    # conditional on the total. This does not replace the paired test.
    ci=stats.binomtest(x,x+y).proportion_ci() if x+y else (0,1)
    def odds(p):return p/(1-p) if p<1 else None
    return dict(pairs=len(diff),per_arm_hashes=width*len(diff),uniform_mean=expected,
                test=x,control=y,difference=y-x,test_nonempty=int((a>0).sum()),
                control_nonempty=int((b>0).sum()),more_control=fav,more_test=unfav,
                ties=len(diff)-fav-unfav,rate_ratio=x/y if y else None,
                poisson_rate_ratio_ci95=[odds(p) for p in ci],
                difference_histogram={int(k):v for k,v in sorted(Counter(diff).items())},
                signflip=signflip(diff),
                sign_only=stats.binomtest(fav,fav+unfav,.5,alternative='greater').pvalue if fav+unfav else 1.,
                uniform_lower_tail=stats.poisson.cdf(x,expected))

def verified(name,folder=out,partial=False):
    plan=jobs(name)
    source=folder/(name+'.jsonl')
    lines=source.read_text().splitlines()
    if len(lines)>len(plan) or (not partial and len(lines)!=len(plan)):
        raise ValueError(f'{source}: {len(lines)} of {len(plan)} completed')
    known=(data/'headers.bin').read_bytes()
    records=[];witnesses=[];prefixes=set()
    for line,(i,a,b,lanes) in zip(lines,plan):
        r=json.loads(line)
        assert (r['height'],r['delta'],r['offset'],tuple(r['lanes']))==(i,a,b,lanes), r
        assert d.bits.iat[i]=='1d00ffff'
        actual=known[80*i:80*(i+1)]
        assert make(i)==actual and hash256(actual)[::-1].hex()==d.hash.iat[i]
        assert a==0 or (e[i]+a>0 and t[i]+b>np.median(t[i-11:i]))
        # Independent counter serialization for the observed early cases.
        value=int(e[i]+a)
        assert 0<value<32768
        code=value.to_bytes(1 if value<128 else 2,'little')
        body=coin(i)
        oldlen=body[41]
        script=body[42:47]+bytes([len(code)])+code
        cb=body[:41]+bytes([len(script)])+script+body[42+oldlen:]
        prefix=actual[:36]+hash256(cb)+(int(t[i])+b).to_bytes(4,'little')+actual[72:76]
        assert prefix==make(i,a,b)[:76] and prefix not in prefixes
        prefixes.add(prefix)
        assert r['hits']==sorted(set(r['hits']))
        if b==0:assert int(inner[i]) in r['hits']
        for k in r['hits']:
            assert k//W in lanes
            h=prefix+k.to_bytes(4,'big')
            digest=hash256(h)
            assert int.from_bytes(digest,'little')<=LIMIT
            witnesses.append(dict(experiment=name,height=i,delta=a,offset=b,
                observed=h==actual,inner=k,lane=k//W,header=h.hex(),hash=digest[::-1].hex()))
        records.append(r)
    return records,witnesses

def ordering(real):
    """Secondary diagnostic. Compare additional hits with actual positions."""
    alt=[];high_exposure=0;low_exposure=0
    for z in real:
        i=z['height'];j=int(inner[i]);p=j%W
        high_exposure+=(W-1-p)*len(FIVE)
        low_exposure+=p*len(FIVE)
        for k in z['hits']:
            if k==j:continue
            alt.append(dict(height=i,real_lane=j//W,other_lane=k//W,
                real_inner=j,alternative=k,real_pos=p/W,alternative_pos=k%W/W,
                same=k//W==j//W,lower_inner=k<j,lower_pos=k%W<p,equal_pos=k%W==p))
    stats_by={}
    for key,subset in [('all',alt),('same',[z for z in alt if z['same']]),('different',[z for z in alt if not z['same']])]:
        stats_by[key]=dict(total=len(subset),lower_inner=sum(z['lower_inner'] for z in subset),
                    lower_pos=sum(z['lower_pos'] for z in subset),equal_pos=sum(z['equal_pos'] for z in subset),
                    expected_lower_pos_given_sample=sum(z['real_pos'] for z in subset))
    stats_by['uniform_alternative_expectation']=dict(higher_position=high_exposure*P,lower_position=low_exposure*P)
    return stats_by,alt

def audit(folder=out,partial=False):
    prim,w1=verified('primary',folder,partial)
    repl,w2=verified('replication',folder,partial)
    x=prim[:len(prim)//3*3]
    r=contrast([len(s['hits']) for s in x[::3]],[len(s['hits']) for s in x[1::3]],5*W)
    u=contrast([sum(k//W in (0,2) for k in s['hits']) for s in repl],
               [sum(k//W in (1,3) for k in s['hits']) for s in repl],2*W)
    actual,alt=ordering(x[2::3])
    info=dict(complete=(len(prim)==768 and len(repl)==384),
        n_templates=len(prim)+len(repl),n_hashes=W*(5*len(prim)+4*len(repl)),
        known_winners=len(x)//3,verified_hits=len(w1+w2),
        primary_pool=len(primary_pool()),replication_pool=len(replication_pool()),
        primary=r,replication=u,real=actual)
    if not partial:
        assert info['complete']
        pd.DataFrame(w1+w2).to_csv(folder/'witnesses.csv',index=False)
        pd.DataFrame(alt).to_csv(folder/'alternatives.csv',index=False)
        (folder/'replay.json').write_text(json.dumps(info,indent=2)+'\n')
    return info

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--partial',action='store_true',help='Allow incomplete runs. No result files are written.')
    parser.add_argument('--folder',type=Path,default=out)
    args=parser.parse_args()
    print(json.dumps(audit(args.folder,args.partial),indent=2))
