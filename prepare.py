"""Freeze candidates per window, rank with a prompting baseline, and label patches separately."""
import re
import sys
import numpy as np
from itertools import groupby
from ink import ask, windows, OUT, DATA, read, save, request, CAT, EMB, clean, pool

LABEL="""只根据游戏更新公告，标记本次已修正、尝试修复、实际调整或已新增的项目涉及的主题。不要推断动机、不要把未来计划、节日折扣宣传、泛泛致谢列入。每项只选最准确的一个主题，每个主题只需一条代表证据。只输出 {"labels":[[主题编号,"公告中逐字连续的原文片段"],...]}。保留英文原文，每段直接复制能说明修改内容的完整短句，不翻译、不省略、不加入新文字。"""
SORT="""你负责游戏产品的排期。预测研发团队最可能在下一次补丁中处理的反馈主题，兼顾影响范围、严重程度和可修复性。每行是[主题编号,反馈评论数,差评数,严重度均值,玩家原话样例]。所有输入主题都要排序，不要增删。只输出 {"order":[主题编号,...]}，最可能的排在最前面。"""

def patch_label(i):
    w=read(DATA/'patches_by_window.json')[i]
    p=w['next_patch']
    assert w['cutoff']==windows()[i]['cutoff']==p['date']
    text=clean(re.sub(r'\[/?(?:p|[bi]|h[1-6]|\*|olist|list|img|spoiler|url)(?:[ =][^\]]*)?\]', ' ', p['contents']))
    result=ask(f'patch_{i:02}',LABEL,text)
    labels={}; invalid=[]
    for t,q in result['labels']:
        t=str(t); q=clean(q)
        if t in CAT and len(q)>=7 and q in text: labels[t]=q
        else: invalid.append([t,q])
    if invalid: print('未通过公告原文检查',i,invalid)
    save(OUT/f'label_{i}.json',dict(labels=labels,unverified=invalid,text=text,title=p['title']))
    return labels

def embedding(job):
    j,quotes=job
    return request(f'vec_{j:04}',dict(model=EMB,dimensions=512,input=quotes),'/embeddings')

def candidates():
    issues=read(OUT/'issues.json')
    quotes=list(dict.fromkeys(x['quote'] for x in issues))
    blocks=pool(embedding,[(j,quotes[j:j+10]) for j in range(0,len(quotes),10)])
    v=np.vstack(blocks)
    v/=np.linalg.norm(v,axis=1,keepdims=True).clip(1e-10)
    table=dict(zip(quotes,v))
    output=[]
    for i,w in enumerate(windows()):
        reviews={r['id']:r for r in w['reviews']}
        grouped=groupby(sorted([x for x in issues if x['window']==i],key=lambda x:x['topic']),key=lambda x:x['topic'])
        rows=[]
        for t,values in grouped:
            values=list(values)
            assert len({x['id'] for x in values})==len(values)
            raw=[reviews[x['id']] for x in values]
            vectors=np.stack([table[x['quote']] for x in values])
            n=len(values)
            sim=vectors @ vectors.T
            coherence=(sim.sum()-n)/(n*(n-1)) if n>1 else 0.
            order=np.argsort(-sim.mean(axis=1),kind='stable')
            evidence=[dict(**values[k],text=clean(raw[k]['text']),positive=raw[k]['positive']) for k in order]
            neg=sum(not r['positive'] for r in raw)
            severity=float(np.mean([x['severity'] for x in values]))
            recency=float(np.mean([(r['created']-w['start'])/(w['cutoff']-w['start']) for r in raw]))
            # No features from later patches or other windows.
            features=[float(np.log1p(n)),neg/n,severity,recency,float(coherence)]
            rows.append(dict(topic=t,name=CAT[t],n=n,neg=neg,features=features,evidence=evidence))
        output.append(rows)
    save(OUT/'candidates.json',output)
    return output

def prompt_rank(job):
    i,rows=job
    payload=[[r['topic'],r['n'],r['neg'],round(r['features'][2],2),[e['quote'] for e in r['evidence'][:4]]] for r in rows]
    if not payload: return []
    res=ask(f'rank_{i:02}',SORT,payload)
    ids=[r['topic'] for r in rows]
    seq=list(dict.fromkeys(str(t) for t in res['order'] if str(t) in ids))
    missing=[t for t in ids if t not in seq]
    if missing: print("missing Qwen topics",i,missing)
    return seq+missing

if __name__=='__main__':
    if sys.argv[1]=='labels':
        pool(patch_label,range(int(sys.argv[2]),int(sys.argv[3])))
    elif sys.argv[1]=='prepare':
        rows=candidates()
        save(OUT/'qwen.json',pool(prompt_rank,list(enumerate(rows))))
