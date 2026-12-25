# 《墨境》玩家反馈手记

**如果把玩家评论整理成一份待办清单，AI 能把下一次补丁真正处理的问题排到前面吗？**

玩家希望换装后对话框里的立绘也能同步变化，下一版新增了三套皮肤。关键词对上了，诉求却没有对上。这个项目把「补丁涉及同一主题」和「补丁回应了具体问题」分开统计。

[下载单文件手记](https://github.com/YanMinLiOfficial/realm-of-ink-feedback/raw/refs/heads/main/demo/index.html) · [查看复核数据](demo/snapshot.json) · [查看排序实现](rank.py)

[![玩家反馈手记，左页为封面，右页对照玩家诉求与补丁说明](demo/preview.png)](demo/index.html)

## 两分钟看结果

用浏览器打开 [demo/index.html](demo/index.html) 的本地副本，翻阅 8 个案例。在「评测」页切换测试区间，比较三种排序。页面内嵌汇总数据，无需联网或密钥。

用 Python 3.9 及以上版本运行以下两条命令，可以从公开的主题排序重新计算指标并检查数据一致性。

```bash
python3 demo/replay.py
python3 -m unittest discover -s tests
```

| 排序方式 | 前十同主题 | 其中具体问题吻合 | 平均 NDCG@10 |
| --- | ---: | ---: | ---: |
| 按提及评论数 | 5 | 2 | 0.401 |
| Qwen 排序 | 7 | 2 | 0.474 |
| 成对逻辑回归 | 4 | 1 | 0.468 |

测试集共 681 条评论。四个区间分别有 27、8、4、25 个候选主题，每期取前十，不足十项时全部展示，合计 32 个位置。Qwen 多命中了两个补丁主题，具体吻合数与按提及数排序持平。**没有观察到更高的具体问题命中数。**

## 产品设计与实现

1. **对齐版本。** [采集脚本](collect.py) 用相邻补丁公告的发布时间划分半开区间，补充识别部分缺少 patchnotes 标签的公告。[合并脚本](windows.py) 校验版本连续性、评论 ID 和编辑时间。历史快照共 1,670 条，剔除 54 条跨期编辑和 3 条空白记录，保留 1,613 条简体中文评论。
2. **保留证据。** [提取脚本](ink.py) 用 Qwen Plus 按 32 类抽取问题、严重度与连续原文片段。清理后能在原评论中找到的引文才保留。401 条评论留下 646 条主题提及，一条评论可涉及多个主题。其余评论不能直接视为无问题。
3. **比较排序。** 三种方法共享[同一组候选](prepare.py)。提及数基线仅省去排序阶段的大模型调用。Qwen 使用提及数、差评数、严重度和代表引文。训练的模型是成对逻辑回归，输入为提及数的对数、差评占比、平均严重度、相对发帖时间和语义相似度。没有微调 Qwen。
4. **冻结后评测。** 按时间使用前 4 个区间的 88 个候选构造 359 个正负比较对，按区间等权训练。用中间 2 个区间选择正则化参数，冻结排序后在后 4 个区间统计命中。[复核脚本](verify.py) 检查引文、排序、指标及拟合梯度。
5. **检查具体问题。** 公告标签和 8 个命中案例由 Codex 辅助整理，具体判断见 [report.py](report.py)。[公开快照](demo/snapshot.json) 只保留计数、主题编号及排序，允许复算指标，无法独立核查原始评论语义。

NDCG@10 衡量排在前面的相关主题能获得多少分。理想排序仅考虑候选中可命中的主题。测试公告的 15 个区间内主题里，12 个出现在候选中。1.11 → 1.12 没有可命中的候选，平均值取其余三个区间的算术平均。

## 从公开数据重新运行

以下流程与无需依赖的演示分开。采集使用 [Steam 新闻](https://partner.steamgames.com/doc/webapi/ISteamNews) 和 [Steam 评论](https://partner.steamgames.com/doc/webapi/IUserReviewsService)。评论可能被修改或删除，接口、模型和输出也可能变化。采集器能按页续跑，后续脚本和标签针对《墨境》1.01 至 1.13 的十个区间。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python collect.py 2597080 --windows 10 --before 2026-12-24
python windows.py
```

完整运行需要自行配置环境变量 DASHSCOPE_BASE_URL 和 DASHSCOPE_API_KEY。前者使用百炼兼容接口的 HTTPS 基础地址，包含 compatible-mode/v1。模型为 qwen-plus-2025-12-01 和 text-embedding-v4。运行 ink.py 和 prepare.py 会向模型服务发送清理后的评论或引文，可能产生费用。请在有权处理这些数据的环境中运行。

```bash
export INK_OUT="data/run-$(date +%Y%m%d-%H%M%S)"
python ink.py
python prepare.py prepare
python rank.py freeze
python rank.py evaluate
python verify.py
python report.py
```

本地证据页生成于 INK_OUT 目录中的「墨境反馈回测.html」，含评论原文和评论 ID，不应随仓库发布。历史案例的具体判断仅适用于原快照。新数据需要重新复核。数据和模型缓存默认排除在 Git 之外。

## 结论边界

- 公告时间只能近似版本边界，无法证明玩家实际使用的版本。补丁没有提及某条建议，也不能说明建议没有价值。
- 排序请求未提供后续公告。开发时已看到部分公告，标签缺少独立人工盲评。修复六批输出缺字段的问题后复用了同一测试集。结果属于历史回测，不能推断玩家满意度、留存或因果效果。
- 本地训练出现过矩阵运算浮点警告。在原快照上检查到标准化特征均为有限值，独立标量计算得到相同排序，目标梯度最大绝对值小于 0.000024。
