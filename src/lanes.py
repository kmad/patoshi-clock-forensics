"""Nonce lane frequencies within and between counter runs."""
from common import *
import json
five=(lane==0)|((lane>=2)&(lane<=5))
def lane_study():
    i=h[L&(h>=21467)&(h<=24228)]
    runs=np.split(i,np.flatnonzero(np.diff(e[i])<0)+1)
    records=[]
    for j in runs:
        z=lane[j]==0
        # Rotate each run intact and count how many alignments put all of
        # lane 0 at counter values under 256.
        good=sum(np.all(e[j][np.roll(z,q)]<=255) for q in range(len(j)))
        assert e[j[-1]]>=500
        records.append(dict(first=j[0],last=j[-1],blocks=len(j),end_counter=e[j[-1]],
            lane0=sum(z),last_lane0=e[j[z][-1]],possible_shifts=good,
            low_counter=sum(e[j]<=255),early=sum(e[j]<=200),late=sum((e[j]>300)&(e[j]<=500)),
            early_lane0=sum(z&(e[j]<=200)),late_lane0=sum(z&(e[j]>300)&(e[j]<=500))))
    df=pd.DataFrame(records)
    df.to_csv(out/'restarts.csv',index=False)
    print('Runs',len(runs),'counts',df[['blocks','lane0','low_counter','early','late','early_lane0','late_lane0']].sum().to_dict())
    print('Conditional rotation fraction',np.prod(df.possible_shifts/df.blocks))
    print('Model expectations for early, late',[(1-np.exp(-k*W*(0xffff*2**208+1)/2**256))*len(runs)*200 for k in [3,2]])
    rows=[]
    for a,b in [(18000,21308),(21467,24228),(24231,25648),(25800,30000)]:
        for source,mask in [('Lopp',L),('high_nonce',u>.25),('higher_nonce',u>.4)]:
            I=(h>=a)&(h<=b)&mask
            for low in (True,False):
                j=h[I&((e<=255)==low)]
                counts=np.bincount(lane[j],minlength=27)
                rows.append(dict(first=a,last=b,source=source,counter='1-255' if low else '256+',total=len(j),
                    **{f'lane{k}':counts[k] for k in range(6)},other=counts[6:].sum()))
    counts=pd.DataFrame(rows)
    counts.to_csv(out/'lane_counts.csv',index=False)
    print(counts[counts.source=='high_nonce'].to_string(index=False))
if __name__=='__main__': lane_study()
