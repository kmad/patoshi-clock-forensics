"""A paired test of one additional timestamp offset on new historical blocks."""
import sys
from pathlib import Path
from itertools import combinations
from collections import Counter
from hashlib import sha256
import argparse
import json
import pandas as pd
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from plans import primary, primary_pool, FIVE
from common import de, e, t, W, data, out
from headers import make, hash256, validate

def plan():
    pool = np.setdiff1d(primary_pool(), primary())
    rng = np.random.default_rng(20261216)
    rows = []
    for lo in range(2000, 16000, 500):
        for jump in (5, 6, 7, 8):
            frame = pool[(pool >= lo) & (pool < lo+500) & (de[pool] == jump)]
            for h in rng.choice(frame, size=2, replace=False):
                i = int(h)
                validate(i, make(i))
                for offset in (-11,-12):
                    key = make(i,-1,offset)[:76]
                    rows.append(dict(height=i,stratum=lo,jump=jump,offset=offset,prefix=key.hex()))
    p = pd.DataFrame(rows)
    assert p.height.nunique() == 224 and p.prefix.nunique() == len(p) == 448
    assert not set(p.height).intersection(primary())
    return p

def freeze():
    raw = plan().to_csv(index=False).encode()
    f = HERE / "clock_plan.csv"
    if f.exists():
        assert f.read_bytes() == raw
    else:
        with f.open("xb") as fd:
            fd.write(raw)
    print('Plan SHA256', sha256(raw).hexdigest())

def run(threads, folder=HERE):
    import fcntl
    import replay
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / ".clock.lock").open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        replay.out = folder
        replay.test()
        tasks = [(r.height,-1,r.offset,FIVE) for r in plan().itertuples()]
        replay.run("clock", tasks, threads=threads)

def dist_test(groups):
    """Exact conditional randomization, allowing all six splits within bin."""
    mass = Counter({0:1})
    obs = 0
    for row in groups:
        a,b,c,d = map(int,row)
        obs += b + c - a - d
        options = Counter(2*sum(x)-sum(row) for x in combinations(map(int,row), 2))
        new = Counter()
        for val,f in mass.items():
            for inc,g in options.items():
                new[val+int(inc)] += f*g
        mass = new
    total = sum(mass.values())
    assert total == 6**len(groups)
    tail = sum(f for val,f in mass.items() if val>=obs)
    return dict(observed=obs,tail=tail,total=total,p=tail/total)

def analyze(folder=HERE):
    frame = plan()
    records = [json.loads(line) for line in (folder/'clock.jsonl').read_text().splitlines()]
    if len(records) != len(frame):
        raise RuntimeError(f'Incomplete study, {len(records)} of {len(frame)}')
    hits=[];witnesses=[]
    raw = (data / "headers.bin").read_bytes()
    previous = [json.loads(line) for line in (out/'primary.jsonl').read_text().splitlines()]
    assert not set(frame.height).intersection(z['height'] for z in previous)
    for r,z in zip(frame.itertuples(),records):
        h = r.height
        assert (h,-1,r.offset,FIVE)==(z['height'],z['delta'],z['offset'],tuple(z['lanes']))
        assert raw[h*80:(h+1)*80] == make(h)
        assert e[h]>1 and de[h]==r.jump and t[h]+r.offset > np.median(t[h-11:h])
        assert z['hits'] == sorted(set(z['hits']))
        hits.append(len(z['hits']))
        for k in z['hits']:
            assert k//W in FIVE
            header=bytes.fromhex(r.prefix)+k.to_bytes(4,'big')
            digest=hash256(header)
            assert int.from_bytes(digest,'little')<=0xffff<<208
            witnesses.append(dict(height=h,jump=r.jump,offset=r.offset,inner=k,
                                  header=header.hex(),hash=digest[::-1].hex()))
    frame['hits'] = hits
    frame['nonempty'] = frame.hits>0
    table = frame.groupby(['stratum','jump','offset']).hits.sum().unstack()
    mat = (table[-11]-table[-12]).unstack()
    test = dist_test(mat.to_numpy())
    cells = frame.groupby(['jump','offset']).agg(n=('height','size'),hits=('hits','sum'),positive=('nonempty','sum')).reset_index()
    frame.drop(columns='prefix').to_csv(folder/'clock_blocks.csv',index=False)
    pd.DataFrame(witnesses).to_csv(folder/'clock_witnesses.csv',index=False)
    result=dict(n=len(frame),hashes=len(frame)*5*W,positive_hits=sum(hits),cells=cells.to_dict(orient='records'),test=test)
    text=json.dumps(result,indent=2)
    (folder/'clock_result.json').write_text(text+'\n')
    print(text)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['freeze','run','analyze'])
    parser.add_argument('--threads',type=int,default=6)
    parser.add_argument('--folder',type=Path,default=HERE)
    args=parser.parse_args()
    freeze()
    if args.mode=='run':run(args.threads,args.folder)
    if args.mode in ('analyze','run'):analyze(args.folder)
