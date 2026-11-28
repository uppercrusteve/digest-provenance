# 上游

## mvanhorn/last30days-skill

- 地址: https://github.com/mvanhorn/last30days-skill
- License: MIT
- 借鉴了什么: 思路层面的两件事——(1) 结论必须带出处，出处不是装饰而是产出的组成部分；(2) 采集与判定收在一个时间窗里，窗口外的材料不许混进结论。
- 没借什么: 它的多平台采集器（Reddit/X/YouTube/HN/Polymarket）、agent 运行时、summarize prompt。那些要联网和凭证，本目录是纯静态检查。
- 搬运情况: 未搬代码，只重写思路。因此不需要保留上游版权头。

## 补充参考

- 仓库 `K-Dense-AI/scientific-agent-skills`（MIT）里 `validated` 标记的做法：只有过了验证的条目才准升级用途。本目录把它用在「引用是否可解析」上，而不是给它做移植。

## 许可结论

两边都 MIT，理论上可以直接搬。这里选择重写，原因是上游是 agent skill（靠模型执行），本目录是 CLI 工具（靠退出码执行），形状差得远，搬过来反而要拆。
