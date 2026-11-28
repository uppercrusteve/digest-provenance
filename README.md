# digest-provenance

给 markdown 摘要做出处体检：每条判断必须带 `owner/repo` 和抓取日期，且引用要能在当天的采集记录里查到。

## 做什么

摘要类产出最容易烂在「听起来像真的」上。这条检查器把三件事变成退出码：

1. **每条判断都得指到具体仓库**：`owner/repo` 或 `https://github.com/owner/repo`，只写 `last30days` 这类简称不算。
2. **每条判断都得带抓取日期**：`YYYY-MM-DD` 或相对写法 `D-3`，且落在窗口内（默认 7 天，含边界）。未来的日期同样判过期。
3. **引用要落地**：给了 `--raw raw.json` 后，裸 token 必须真出现在当天的采集记录里，编一个 `mvanhorn/not-a-real-repo` 会当场被拦；写的日期和 `collectedAt` 不一致记 warn。

只扫指定小节（默认「可借鉴模式」「反模式与坑」「转化机会」），代码围栏里的示例行不参与判定。退出码 `0` 干净、`1` 有 error、`2` 用法或读取错误，可以直接挂进 `verify`。

## 怎么跑

无依赖，Python 3.9+：

```bash
python provlint.py digest.md --raw raw.json --today 2026-11-29
```

干净样例退出 0，坏样例退 1：

```bash
python provlint.py fixtures/good.md --raw fixtures/raw.json --today 2026-11-29; echo $?
python provlint.py fixtures/mixed.md --raw fixtures/raw.json --today 2026-11-29; echo $?
```

常用开关：

| 开关 | 作用 |
|---|---|
| `--today YYYY-MM-DD` | 固定基准日，便于回放历史 digest |
| `--window 7` | 允许回溯的天数，`0` 表示只认当天 |
| `--sections a,b` | 换掉默认小节名 |
| `--json` | 输出结构化结果，字段含 `line/code/severity` |

测试：

```bash
python -m unittest discover -s . -t .
```

`--raw` 可省略，省略时只看形状：`owner/repo` 长得对就放行，不校验真伪。想防编造必须给 raw。

## 上游

`mvanhorn/last30days-skill`（MIT）。借的是「时间窗收敛 + 出处强制」这个 contract 的形状，代码一行没搬，实现从零写。详见 `upstream.md`。

## 许可

MIT，见 `LICENSE`。上游同为 MIT，但本目录只重写思路，不含上游代码。

## 原创

上游在**生成**环节靠 agent 自觉把出处写上，写完没人复核；我们在**事后**把它变成静态规则，并把每条引用回查到当天的 `raw.json`——编出来的仓库、抄错的日期、只写简称的条目都会被退出码拦下。

## 已知边界

- 判定靠正则，中文里夹的 `A/B` 会被当引用候选；给了 `--raw` 就按采集记录净化，没给时可能误放。
- `bin/lib`、`src/lib` 之类路径写进了 `PATH_NOISE`，新项目结构要补。
- 只查有没有出处和日期，不查「出处是否支持这条结论」——那一步还得人看。
- 缺小节本身也算 PROV002，行号记 0，方便一眼看出是模板退化而不是某一条写错。
