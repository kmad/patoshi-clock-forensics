"""Explore the joint law of elapsed header seconds and counter advances."""
from common import *
from scipy.optimize import minimize
from scipy.special import ndtr
import json
epochs=[(2000,16563,1500),(16564,24230,2700),(24231,26918,7200),(26919,49973,5100)]
def intervals(i=lopp):
    a=i[:-1];b=i[1:]
    x=pd.DataFrame(dict(start=a,end=b,blocks=b-a,step=e[b]-e[a],seconds=t[b]-t[a]))
    x['corrected']=(10*x.seconds-111*x.step)/10.
    return x
def select(df,lo,hi,maxstep=1000):
    return df[df.end.between(lo,hi)&df.step.between(1,maxstep)]
def uniform_fit(y,x,guess,blur=1,eps=.02):
    # Uniform + small, broad contamination background; convolve endpoints
    # with a fixed second of Gaussian noise for stable numerical fitting.
    def loss(p):
        beta,lower,upper=p
        if upper<=lower: return 1e20
        r=y-beta*x
        likelihood=(ndtr((upper-r)/blur)-ndtr((lower-r)/blur))/(upper-lower)
        return -np.log((1-eps)*likelihood+eps/np.pi/10000/(1+(y/10000.)**2)).sum()
    best=min((minimize(loss,[start,300,guess],method='Nelder-Mead',
                       options={'maxiter':1000}) for start in [10.,11.,11.1,11.2,12.]),key=lambda opt:opt.fun)
    assert best.success
    return np.round(best.x,4).tolist()
def range_ok(r,U):
    return (r>=299)&(r<=U+1)

def describe(g,U,fit=True):
    y=g.seconds.to_numpy();x=g.step.to_numpy();r=g.corrected.to_numpy()
    middle=r[(r>=300)&(r<=U)]
    dct=dict(n=len(g),below=int(sum(r<299)),above=int(sum(r>U+1)),
             in_window=int(sum(range_ok(r,U))),raw_in_window=int(sum(range_ok(y,U))),
             raw_overshoots=int(sum(y>U+1)),below_300=int(sum(r<300)),above_exact=int(sum(r>U)),
             mean_inside=np.mean(middle),ks_distance=stats.kstest((middle-300)/(U-300),'uniform').statistic,
             steps_median=float(np.median(x)),steps_avg=float(np.mean(x)),histogram=np.histogram(middle,bins=np.linspace(300,U,13))[0].tolist())
    if fit:
        dct['fit']=uniform_fit(y,x,U)
        dct['fit_blur3']=uniform_fit(y,x,U,blur=3)
        dct['fit_blur_half']=uniform_fit(y,x,U,blur=.5)
    return dct

def timing_null(g,U,reps=1999):
    # Shuffle in successive small groups of selected observations.
    # These are association diagnostics following exploratory selection.
    rng=np.random.default_rng(147)
    y=g.seconds.to_numpy();x=g.step.to_numpy()
    blocks=[np.arange(j,min(j+50,len(x))) for j in range(0,len(x),50)]
    counts=np.zeros(reps,dtype=int)
    for i in blocks:
        perm=rng.permuted(np.broadcast_to(x[i],(reps,len(i))),axis=1)
        counts+=range_ok(y[i]-11.1*perm,U).sum(1)
    return [round(float(np.mean(counts)),2),float(np.std(counts)),int(np.max(counts))]
def changes(g,old,new):
    # Given the observed menu of ceilings, locate each change by comparing
    # robust uniform likelihoods. Consecutive gaps are not independent.
    def logp(U):
        return np.log(.98*range_ok(g.corrected.to_numpy(),U)/(U-300)+.02/10000)
    scores=np.cumsum(logp(old)-logp(new))
    j=int(np.argmax(scores)); support=np.flatnonzero(scores.max()-scores<=2)
    return dict(last_old=int(g.end.iloc[j]),first_new=int(g.end.iloc[j+1]),
                first_new_near_opt=[int(g.end.iloc[support[0]+1]),int(g.end.iloc[support[-1]+1])])
def timing():
    f=intervals()
    values=[]
    f.to_csv(out/'intervals.csv',index=False)
    for lo,hi,U in epochs:
        g=select(f,lo,hi)
        item=describe(g,U)
        item.update(lo=lo,hi=hi,upper=U,permuted=timing_null(g,U))
        item['adjacent']=describe(g[g.blocks==1],U,False)
        item['interleaved']=describe(g[g.blocks>1],U,False)
        item['step40']=describe(select(f,lo,hi,40),U,False)
        item['any_rise']=describe(select(f,lo,hi,100000),U,False)
        values.append(item)
        print(lo,{k:item[k] for k in ['n','in_window','raw_in_window','below','above','fit','fit_blur_half','fit_blur3','permuted']})
    changepoints=[changes(select(f,lo,hi),old,new) for lo,hi,old,new in
                  [(14000,18000,1500,2700),(22000,25500,2700,7200),(25500,29500,7200,5100)]]
    print(changepoints)
    (out/'timing.json').write_text(json.dumps(dict(periods=values,changes=changepoints),indent=2)+'\n')
if __name__=='__main__': timing()
