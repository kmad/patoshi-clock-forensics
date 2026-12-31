"""Static SVG figures for the report. Reads local data and results."""
import json, os
os.environ.setdefault('MPLCONFIGDIR', '/tmp/mpl-patoshi')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import out, np, pd

fig_dir = out / 'figures'
fig_dir.mkdir(exist_ok=True)
INK, MUTED, A, B = '#142d33', '#52656a', '#006d63', '#b44123'
plt.rcParams.update({'font.family': 'sans-serif', 'font.size': 10, 'axes.spines.top': False,
                     'axes.spines.right': False, 'axes.edgecolor': MUTED, 'axes.labelcolor': INK,
                     'xtick.color': MUTED, 'ytick.color': MUTED, 'svg.fonttype': 'none',
                     'svg.hashsalt': 'patoshi-history'})
from timing import epochs as ERAS

def save(fig, name):
    fig.tight_layout()
    fig.savefig(fig_dir / f'{name}.svg', metadata={'Date': None})
    plt.close(fig)

def timing():
    iv = pd.read_csv(out / 'intervals.csv')
    iv = iv[(iv.step > 0) & (iv.step <= 1000)]
    # 1. Era 1 histogram, raw vs corrected.
    z = iv[(iv.end >= 2000) & (iv.end <= 16563)]
    fig, ax = plt.subplots(figsize=(7, 3.2))
    bins = np.arange(0, 2400, 30)
    ax.hist(z.seconds, bins, color=MUTED, alpha=.45, label='Raw gap between labelled blocks')
    ax.hist(z.corrected, bins, color=A, histtype='step', lw=1.6, label='Gap − 11.1 s × ExtraNonce steps')
    for x in (300, 1500): ax.axvline(x, color=INK, lw=.8, ls=':',ymax=.80)
    ax.set(xlabel='seconds', ylabel='gaps', title='The adjusted gap fills 300–1,500 seconds at heights 2,000–16,563')
    ax.set_ylim(0,ax.get_ylim()[1]*1.27)
    ax.legend(frameon=False, fontsize=8.5, loc='upper right')
    save(fig, 'timing_era1')
    # 2. Corrected residual vs height, all eras.
    z = iv[(iv.end >= ERAS[0][0]) & (iv.end <= ERAS[-1][1])]
    fig, ax = plt.subplots(figsize=(7, 3.4))
    ax.scatter(z.end, z.corrected / 60, s=.6, color=A, alpha=.35, lw=0, rasterized=True)
    for lo, hi, top in ERAS:
        ax.hlines([5, top / 60], lo, hi, color=B, lw=1.2)
    ax.set(ylim=(0, 140), xlabel='block height', ylabel='corrected gap (minutes)',
           title='The floor stays near five minutes as the ceiling changes')
    save(fig, 'timing_eras')

def replay():
    p = out / 'replay.json'
    if not p.exists(): return False
    r = json.loads(p.read_text())
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.6))
    for ax, key, labels, title in [
            (axes[0], 'primary', ('ExtraNonce−1, t−11 s', 'ExtraNonce−1, t+11 s'), 'Primary · 2009 five lanes'),
            (axes[1], 'replication', ('Active lanes 0, 2', 'Control lanes 1, 3'), 'Replication · two lanes')]:
        x = r[key]
        vals = [x['test'], x['control']]
        ax.bar([0, 1], vals, color=[A, MUTED], width=.6)
        for k, v in enumerate(vals):
            ax.text(k, v - 2 if v>5 else v+1, str(v), ha='center',
                    va='top' if v>5 else 'bottom', fontsize=10, color='white' if v>5 else INK, weight='bold')
        m = x['uniform_mean']
        ax.axhline(m, color=B, ls='--', lw=1)
        ax.text(-.25, max(vals + [m])*1.18, f'random expectation {m:.1f}', fontsize=8, color=B, va='center')
        ax.set_ylim(0, max(vals + [m]) * 1.25)
        ax.set_xticks([0, 1], labels, fontsize=8.5)
        ax.set_title(f"{title}\n{x['pairs']} blocks · paired p = {x['signflip']['p']:.2g}", fontsize=11)
        ax.set_ylabel('valid solutions')
    save(fig, 'replay')
    return True

def pizza():
    from common import n, de, dt
    rewards=pd.read_csv(out/'pizza_rewards.csv').height.to_numpy()
    ends=rewards[1:][np.diff(rewards)==1]
    ends=ends[(ends>=56000)&(ends<=56943)]
    assert len(ends)==17 and (dt[ends]>0).all()
    rates=((de[ends]-1)*2**32+n[ends])/dt[ends]/1e6
    fig,ax=plt.subplots(figsize=(8.4,3.9))
    # Category spacing makes the three close consecutive heights legible.
    labels=[f'{i:,}' for i in ends]
    ax.axhspan(14.79,15.88,color=A,alpha=.1)
    for j,(i,v) in enumerate(zip(ends,rates)):
        if v<=0 or v>22:
            ax.scatter(j,21 if v>22 else 1.2,marker='^' if v>22 else 'x',color=B)
            text=f'{v:,.0f}' if v>22 else 'fall'
            ax.text(j,22.3 if v>22 else 2.3,text,ha='center',fontsize=8,color=B)
        else:
            ax.scatter(j,v,color=A if 14.79<=v<=15.88 else B,s=32)
    ax.set_xticks(np.arange(len(ends)),labels,rotation=45,ha='right',fontsize=8)
    ax.set(ylim=(0,25),ylabel='Million nonce steps per second',
           xlabel='Height of later reward  ·  Triangles are off scale  ·  A falling counter gives no rate',
           title='All 17 consecutive reward pairs in the pizza window')
    save(fig, 'pizza_speeds')

def restarts():
    from common import h, L, e, lane
    i = h[L & (h >= 21467) & (h <= 24228)]
    fig, ax = plt.subplots(figsize=(7, 2.8))
    z = lane[i] == 0
    ax.scatter(i[~z], e[i][~z], s=2, color=MUTED, alpha=.5, lw=0, label='other lanes')
    ax.scatter(i[z], e[i][z], s=10, color=B, label='lane 0')
    ax.axhline(255, color=INK, lw=.8, ls=':')
    ax.set(yscale='log', xlabel='block height', ylabel='ExtraNonce',
           title='Lane 0 appears only at ExtraNonce ≤ 255 after each restart (11 runs)')
    ax.legend(frameon=False, fontsize=8, loc='lower right')
    save(fig, 'restarts')

if __name__ == '__main__':
    timing(); pizza(); restarts()
    print('replay figure', 'written' if replay() else 'skipped (replay.json absent)')
    print(sorted(p.name for p in fig_dir.iterdir()))
