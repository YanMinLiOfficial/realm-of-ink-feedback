"""Render a standalone local review dashboard from an evaluated run."""
from ink import OUT, read, BASE, windows, save
import hashlib, json
from datetime import datetime, timezone, timedelta

# Post-hoc audit of union of the test top-10 topic hits. No training inputs.
AUDIT={
'6/1':[True,'玩家明确提出降低特效以提升帧率。补丁新增特效质量设置，并降低特效的性能开销。'],
'6/9':[False,'评论集中在伤害跳字和敌我特效遮挡。公告提供低画质选项，但未直接说明解决了这些遮挡。'],
'6/11':[False,'玩家反馈流派差距和特定墨宝强度，公告只明确了蚩尤墨的伤害改动。'],
'6/22':[False,'玩家希望对话框同步皮肤立绘，补丁新增了三套皮肤。'],
'7/7':[False,'原话讨论角色过强、缺少战斗交互，公告调整的是特定重击的释放提示。'],
'9/2':[True,'玩家报告退出后重进黑屏，补丁明确提及返回主菜单及继续游戏时的黑屏。'],
'9/8':[False,'玩家抱怨闪避手感或次数，公告改动的是特定墨宝的索敌范围。'],
'9/13':[False,'评论讨论追踪弹等敌人攻击，补丁处理的是特定敌人无法召唤。'],
}
def dt(x):
    return datetime.fromtimestamp(x,timezone(timedelta(hours=8))).strftime('%m/%d %H:%M')

def build():
    f=read(OUT/'frozen.json'); scores=read(OUT/'scores.json')
    rows=read(OUT/'candidates.json')
    all_hits=set()
    result=[]
    for i,(w,group,y,orders) in enumerate(zip(windows(),rows,scores['truth'],f['orders'])):
        dates={r['id']:dt(r['created']) for r in w['reviews']}
        for row in group:
            for e in row['evidence']:e['date']=dates[e['id']]
        if i>=6:
            all_hits.update(f'{i}/{k}' for order in orders.values() for k in order[:10] if k in y)
        result.append(dict(version=w['start_version'],start=dt(w['start']),end=dt(w['cutoff']),
            count=len(w['reviews']),rows=group,labels=y,orders=orders))
    # Never apply the original case judgments to new candidate evidence.
    snapshot = hashlib.sha256((OUT/'candidates.json').read_bytes()).hexdigest()
    reviewed = snapshot == 'a5c5ea6025635e7f9ec7dddf34b1e9a08d6f862b8d713c856f855b210138e482' and all_hits == set(AUDIT)
    audit = AUDIT if reviewed else {}
    if not reviewed:
        print('New evidence: exact matches require a new audit.')
    for m,t in scores['test'].items():
        t['specific']=sum(AUDIT[f'{i}/{k}'][0] for i in range(6,10)
                       for k in f['orders'][i][m][:10] if k in scores['truth'][i]) if reviewed else None
    obj=dict(windows=result,metrics=scores['test'],audit=audit,reviewed=reviewed)
    save(OUT/'audit.json',dict(audit=audit,metrics=scores['test']))
    html=(BASE/'report.html').read_text().replace('__DATA__',json.dumps(obj,ensure_ascii=False).replace('<','\\u003c'))
    (OUT/'墨境反馈回测.html').write_text(html)
    print('strict checks:',{m:t['specific'] for m,t in scores['test'].items()})

if __name__=='__main__': build()
