from pathlib import Path
import re
import numpy as np
import pandas as pd
from scipy import stats
root=Path(__file__).resolve().parents[1]
data=root/'data'
out=root/'results'
d=pd.read_csv(data/'blocks_0_70000.csv', keep_default_na=False)
h,t,n,e,ntx=[d[c].to_numpy(dtype=np.int64) for c in ('height','time','nonce','extranonce','ntx')]
lopp=np.array([int(x) for x in re.search(r'\$patoshiBlocks = array\(([^)]+)\)',(data/'lopp.php').read_text())[1].split(',')])
L=np.isin(h,lopp)
b=n%256
band=(b<10)|((b>=19)&(b<=58))
u=n/2**32
v=(n.astype('uint32').byteswap()%2**24)/2**24
dt=np.diff(t,prepend=t[0])
de=np.diff(e,prepend=e[0])
pair=L&np.roll(L,1)
np.set_printoptions(suppress=True, precision=4, linewidth=160)
W=163840000
inner=n.astype('uint32').byteswap().astype('int64')
lane=inner//W
pos=(inner%W)/W
core=(lane==0)|(lane==2)
