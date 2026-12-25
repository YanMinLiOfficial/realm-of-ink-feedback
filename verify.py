"""离线复核缓存证据、排序及加权逻辑回归梯度。"""
import math
from ink import OUT,read,windows,clean
from rank import metric,aggregate,METHODS

def verify():
    rows=read(OUT/'candidates.json')
    f=read(OUT/'frozen.json')
    s=read(OUT/'scores.json')
    m=f['model']
    grad=m['coef'][:]
    def dot(a,b):return math.fsum(x*y for x,y in zip(a,b))
    pairs=0
    for i,(w,group,orders,y) in enumerate(zip(windows(),rows,f['orders'],s['truth'])):
        reviews={r['id']:clean(r['text']) for r in w['reviews']}
        Z={}
        for r in group:
            assert r['n']==len({e['id'] for e in r['evidence']})
            for e in r['evidence']:
                assert e['quote'] in reviews[e['id']] and e['topic']==r['topic']
            z=[(v-u)/d for v,u,d in zip(r['features'],m['mean'],m['std'])]
            assert all(math.isfinite(x) for x in z)
            Z[r['topic']]=z
        assert orders['pairwise']==sorted(Z,key=lambda t:(-dot(Z[t],m['coef']),int(t)))
        for k in METHODS:
            assert sorted(orders[k])==sorted(Z)
            assert metric(orders[k],y)==s['metrics'][i][k]
        if i>=4: continue
        dx=[[u-v for u,v in zip(Z[t],Z[j])] for t in Z if t in y for j in Z if j not in y]
        pairs+=len(dx)
        for d in dx:
            factor=2*m['C']/len(dx)/(1+math.exp(dot(m['coef'],d)))
            grad=[g-factor*x for g,x in zip(grad,d)]
    assert pairs==m['pairs']
    print('pairs',pairs,'max_abs_gradient',max(map(abs,grad)))
    assert max(map(abs,grad))<.005
    for method in METHODS:
        assert s['test'][method]==aggregate([u[method] for u in s['metrics'][6:]])
    assert metric(['a','b'],{'a'})['ndcg']==1
    assert metric([],{'a'})['ndcg'] is None
    print('OK: evidence, finite features, independent scalar ranks, metrics, fit')

if __name__=='__main__':verify()
