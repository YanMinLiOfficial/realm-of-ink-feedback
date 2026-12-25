"""Time split, RankNet-style pairwise logistic regression, frozen test predictions."""
from pathlib import Path
import hashlib,sys,math,re
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from ink import DATA,OUT,BASE,read,save,CAT,windows,clean

FEATURES=['log_mentions','negative_share','mean_severity','mean_relative_time','semantic_cohesion']
METHODS=['frequency','qwen','pairwise']
def labels(source, offset):
    all_y=[]
    for i,keys in enumerate(read(BASE/source),offset):
        row=read(DATA/'patches_by_window.json')[i]
        assert row['cutoff']==windows()[i]['cutoff']==row['next_patch']['date']
        text=clean(re.sub(r'\[/?(?:p|[bi]|h[1-6]|\*|olist|list|img|spoiler|url)(?:[ =][^\]]*)?\]', ' ',row['next_patch']['contents'])).replace('\\[','[')
        sentences=re.split(r'(?<=[.!?。])\s+',text)
        evidence={k:next((s for s in sentences if phrase in s),'') for k,phrase in keys.items()}
        assert all(k in CAT and v for k,v in evidence.items()), (i,evidence)
        all_y.append(evidence)
    return all_y

def train(rows,truth,c):
    scale=StandardScaler().fit([r['features'] for group in rows[:4] for r in group])
    pairs=[];weights=[]
    for group,y in zip(rows[:4],truth[:4]):
        x=scale.transform([r['features'] for r in group])
        diffs=[x[i]-x[j] for i,r in enumerate(group) for j,s in enumerate(group)
               if r['topic'] in y and s['topic'] not in y]
        pairs.extend(diffs)
        weights.extend([1/len(diffs)]*len(diffs) if diffs else [])
    X=np.array(pairs)
    clf=LogisticRegression(C=c,fit_intercept=False,random_state=0,max_iter=1000)
    clf.fit(np.vstack((X,-X)),[1]*len(X)+[0]*len(X),sample_weight=weights*2)
    return dict(features=FEATURES,C=c,pairs=len(X),mean=scale.mean_.tolist(),
                std=scale.scale_.tolist(),coef=clf.coef_[0].tolist())

def ordering(group,model,qwen):
    def score(r):
        z=(np.array(r['features'])-model['mean'])/model['std']
        return float(z@model['coef'])
    assert sorted(qwen)==sorted(r['topic'] for r in group)
    def ordered(key):
        return [r['topic'] for r in sorted(group,key=lambda r:(-key(r),int(r['topic'])))]
    return dict(frequency=ordered(lambda r:r['n']),qwen=qwen,pairwise=ordered(score))

def metric(order,y,k=10):
    top=order[:k]
    h=sum(t in y for t in top)
    m=len(set(order)&set(y))
    dcg=sum(1/math.log2(i+2) for i,t in enumerate(top) if t in y)
    ideal=sum(1/math.log2(i+2) for i in range(min(m,k)))
    return dict(hits=h,slots=len(top),reachable=m,announced=len(y),
                precision=h/len(top) if top else None, recall=h/m if m else None,
                ndcg=dcg/ideal if ideal else None,all_recall=h/len(y) if y else None)

def aggregate(ms):
    def avg(field):
        xs=[m[field] for m in ms if m[field] is not None]
        return sum(xs)/len(xs) if xs else None
    return dict(hits=sum(m['hits'] for m in ms),slots=sum(m['slots'] for m in ms),
                reachable=sum(m['reachable'] for m in ms),announced=sum(m['announced'] for m in ms),
                macro_ndcg=avg('ndcg'),macro_recall=avg('recall'),macro_precision=avg('precision'),
                macro_all_recall=avg('all_recall'),valid=sum(m['ndcg'] is not None for m in ms))

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def freeze():
    rows=read(OUT/'candidates.json'); qwen=read(OUT/'qwen.json')
    assert len(rows)==len(qwen)==10
    y=labels('dev_labels.json',0)
    assert len(y)==6
    trial=[]
    for c in [0.03,0.3,3.]:
        model=train(rows,y,c)
        scores=aggregate([metric(ordering(rows[i],model,qwen[i])['pairwise'],y[i]) for i in [4,5]])
        trial.append(dict(C=c,dev=scores['macro_ndcg']))
    best=max(trial,key=lambda r:r['dev'] if r['dev'] is not None else -1)
    model=train(rows,y,best['C'])
    orders=[ordering(group,model,q) for group,q in zip(rows,qwen)]
    frozen=dict(model=model,grid=trial,orders=orders,dev_truth=y,
                digests={k:digest(OUT/k) for k in ['candidates.json','issues.json','qwen.json']},
                source=digest(DATA/'reviews_by_window.json'),code=digest(Path(__file__)))
    path=OUT/'frozen.json'
    if path.exists(): assert frozen==read(path), 'use new INK_OUT'
    else: save(path,frozen)
    print(model,trial,'frozen',digest(path))
    for i in range(6): print(i,len(rows[i]),[metric(orders[i][m],y[i])['hits'] for m in METHODS])

def evaluate():
    frozen=read(OUT/'frozen.json')
    assert all(digest(OUT/k)==v for k,v in frozen['digests'].items())
    assert frozen['source']==digest(DATA/'reviews_by_window.json')
    assert digest(Path(__file__))==frozen['code']
    truth=frozen['dev_truth']+labels('test_labels.json',6)
    assert len(truth)==10
    results=[]
    for i,(orders,y) in enumerate(zip(frozen['orders'],truth)):
        v={m:metric(orders[m],y) for m in METHODS}
        print(i,len(orders['frequency']),[v[m]['hits'] for m in METHODS],v['frequency']['reachable'],len(y))
        results.append(v)
    test={m:aggregate([r[m] for r in results[6:]]) for m in METHODS}
    print(test)
    report=dict(test=test,metrics=results,truth=truth,freeze=digest(OUT/'frozen.json'))
    target=OUT/'scores.json'
    if target.exists():assert read(target)==report
    else:save(target,report)

if __name__=='__main__':
    {'freeze':freeze,'evaluate':evaluate}[sys.argv[1]]()
