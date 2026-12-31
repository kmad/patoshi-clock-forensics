"""Look for a return of the two specific nonce profiles in later years."""
from common import *
from scipy.special import bdtrc
raw=(data/'long.bin').read_bytes()[:478559*80]
A=np.frombuffer(raw,'<u4').reshape(-1,20)
T=A[:,17].astype('int64')
N=A[:,19]
J=N.byteswap()//W
H=np.arange(len(A))
M=np.concatenate((np.zeros((1,9),dtype=int),np.cumsum(J[:,None]==np.arange(9),axis=0)))
def scan(lo,hi):
    runs=[]
    for size in [128,512,2048,8192]:
        a=np.arange(lo,hi-size+1,size//4)
        counts=M[a+size]-M[a]
        for name,test,null in [('two',[2],[1,3]),('five',[2,3,4,5],[1,6,7,8])]:
            zero=counts[:,0]
            tr=counts[:,test].sum(1)
            ct=counts[:,null].sum(1)
            p0=stats.binom.sf(zero-1,zero+ct,1/(1+len(null)))
            p2=stats.binom.sf(tr-1,tr+ct,len(test)/(len(test)+len(null)))
            runs.append(pd.DataFrame(dict(profile=name,start=a,end=a+size-1,size=size,
                **{f'L{j}':counts[:,j] for j in range(9)},p0=p0,ptest=p2,p=np.maximum(p0,p2))))
    r=pd.concat(runs,ignore_index=True)
    r['bonferroni']=np.minimum(1,r.p*len(r))
    return r
if __name__=='__main__':
    r=scan(70001,len(A))
    print('Total windows x profiles',len(r))
    r.to_csv(out/'recurrence.csv',index=False)
    for name in ['two','five']:
        z=r[r.profile==name]
        print(name,'adjusted p<.05',sum(z.bonferroni<.05))
        print(z.nsmallest(4,'p').to_string(index=False))
        print(z.nsmallest(1,'ptest').to_string(index=False))
    # Patoshi's five-lane profile leaves lane 1 nearly empty. A flagged window is only a
    # lookalike if lane 1 is also depleted: require L1 below a quarter of mean(L2..L5).
    flagged=r[r.bonferroni<.05].copy()
    flagged['L1_vs_mean_L2_5']=flagged.L1/flagged[['L2','L3','L4','L5']].mean(axis=1)
    flagged['lane1_gap']=flagged.L1_vs_mean_L2_5<.25
    flagged.to_csv(out/'recurrence_flags.csv',index=False)
    summary=dict(windows=len(r),flagged={k:int((flagged.profile==k).sum()) for k in ['two','five']},
                 flagged_with_lane1_gap=int(flagged.lane1_gap.sum()),
                 L1_ratio_range=[float(flagged.L1_vs_mean_L2_5.min()),float(flagged.L1_vs_mean_L2_5.max())] if len(flagged) else None)
    print('flag summary',summary)
    (out/'recurrence.json').write_text(__import__('json').dumps(summary,indent=2)+'\n')
    r=scan(50000,70001)
    print('early comparison',r[r.profile=='two'].nsmallest(1,'p').to_string(index=False))
    for a,z in [(50000,54317),(54317,70001),(70001,75001),(75001,90001),(90001,120001),(120001,150001),(150001,200001),(200001,250001),(250001,350001),(350001,478559)]:
        print(a,z,M[z]-M[a],(z-a)*W/2**32)
