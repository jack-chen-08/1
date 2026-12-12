# 证据索引 · 2660（AC ↔ 可复核证据）

面向机器核查：每条验收给出**判据 / 仓内纯文本证据 / 复跑命令 / 本轮实测数字**，证据均为仓内文本，无需看图。

| # | 客户验收原文 | 判据 | 仓内证据 | 复跑命令 | 本轮实测（2026-12-12, Node v22.22.3） |
|---|---|---|---|---|---|
| AC1 | 单元测试覆盖 6 种状态之间的转换，覆盖率报告 ≥80% | 6 个状态在单个用例内全部真实到达；非法转换抛 `ILLEGAL_TRANSITION`；覆盖率报告 line ≥80% | `docs/run/ac1.log`、`docs/run/coverage.log`、`test/player.test.js`(AC1) | `npm test` / `node --test test/player.test.js --test-name-pattern AC1` | 6 态全覆盖；非法转换 3 处断言全抛；`player.js` line **96.74%** / branch **81.54%** / func 100%（all files 98.24% / 89.19%） |
| AC2 | 模拟播放链接过期错误后自动续播，position 误差不超过 1 秒（单元测试） | 注入过期错误（`ERR_LINK_EXPIRED` 业务码 / 微信 10002、10004 可疑失效）后触发重取地址 + 续播 + seek 原位置；断言 `drift ≤ 1`；连续失败最多重试 2 次后落 `error` | `docs/run/ac2.log`、`test/player.test.js`(AC2)、`docs/run/probe_semantics.log` | `node --test test/player.test.js --test-name-pattern AC2` | 出错位置 42.4s → 续播后 42.4s，`drift = 0`，`attempt = 1`；`refresh` 1 次、`seek(42.4)` 1 次；10004 可疑失效路径 `drift = 0`；重取失败 2 次后 `EXPIRY_RETRY_EXHAUSTED`、状态 `error` |
| AC3 | 进度上报失败时写入本地缓存，下次成功后补发并清空（单元测试） | 失败后本地缓存 1 条；下次成功后先发本次再补发缓存；补发按写入顺序；补发成功清空 | `docs/run/ac3.log`、`test/player.test.js`(AC3) | `node --test test/player.test.js --test-name-pattern AC3` | 缓存 1 条 → 上报序列 `[13, 12]` → store `[]`（清空）；两条缓存时序列 `[30, 10, 20]`、`resent = 2` |
| AC4 | external_embed 节目调用 play 抛出 EXTERNAL_HOSTED，且不调用后台音频接口（单元测试） | 抛错码 `EXTERNAL_HOSTED`；宿主接口调用次数 0；状态保持 idle | `docs/run/ac4.log`、`test/player.test.js`(AC4) | `node --test test/player.test.js --test-name-pattern AC4` | `host.calls = []`（调用 0 次）；`state = idle`；`track = null` |

## 一键复现全部证据

```bash
npm test                                    # 5 用例全绿 + 覆盖率报告
node --test --experimental-test-coverage test/player.test.js > docs/run/ac_all.log 2>&1
node docs/run/probe_semantics.js            # 过期判定函数 6 条输入的实测输出
```

## 产物体量

| 项 | 数值 |
|---|---|
| 源码 | `src/player.js` 215 行（含单例 `getPlayer()`、重试计数 `MAX_EXPIRY_RETRIES = 2`） |
| 用例 | 5 个（4 条 AC 一一对应 + 1 个防御性用例），5 passed / 0 failed |
| 覆盖率（对象 `src/player.js`） | line 96.74% / branch 81.54% / func 100%，未覆盖行 97-99、147-149、155 |
| 交付形态差异 | 交付为 `miniprogram/services/podcast-player.ts` + jest + `wx` mock；原型为 Node CJS + 内置 test runner，断言可逐条迁移（详见 README「原型边界」）|
