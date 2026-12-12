# 2660 · 小程序全局播放器服务 —— 可运行原型与 AC 证据

对应客户工单【S6-POD-024】会员空间平台 · 小程序全局播放器服务：后台音频封装与播放队列。
本分支是该单**投标前已跑通的逻辑原型**：状态机、链接过期续播、进度上报重试、外链节目拒绝四处行为均在 Node 下真跑通过，
宿主（`wx.getBackgroundAudioManager`）以 adapter 注入方式隔离，故可在无微信运行时的情况下逐条验证 AC。

- 运行环境：Node v22.22.3（本机实测），无第三方依赖
- 一键复跑：`npm test`（= `node --test --experimental-test-coverage test/player.test.js`）
- 逐条 AC 复跑：`node --test test/player.test.js --test-name-pattern AC1`（AC2/AC3/AC4 同理）

## 本轮实测（2026-12-12）

```
# tests 5   # pass 5   # fail 0
player.js | line 96.74% | branch 81.54% | funcs 100.00%
all files | line 98.24% | branch 89.19% | funcs 96.72%
```

逐条 AC 原始输出：`docs/run/ac1.log … ac4.log`；全量合跑与覆盖率：`docs/run/ac_all.log`、`docs/run/coverage.log`。

## 文件

| 文件 | 作用 |
|---|---|
| `src/player.js` | 状态机（idle/loading/playing/paused/ended/error 六态 + 显式转换表 `ALLOWED` + `_go()` 校验）、链接过期续播 `_resumeAfterExpiry()`（重取链接 → 续播 → seek 原位置，最多 2 次）、进度上报缓存与补发 `reportProgress()`、外链节目 `play()` 首行硬拒绝、模块级单例 `getPlayer()` |
| `test/player.test.js` | 4 个用例与 4 条 AC 一一对应 + 1 个防御性用例（单例、缺注入、多条目补发顺序、非法入参）；宿主用 `MockHost` 注入，不依赖微信运行时 |
| `docs/state-diagram.md` | 六态转换图（含非法转换）|
| `docs/run/*.log` | 每条 AC 单独跑的 TAP 原始输出与覆盖率报告，不裁剪 |
| `EVIDENCE_INDEX.md` | AC ↔ 判据 ↔ 仓内证据 ↔ 复跑命令 ↔ 本轮实测数字 |

## AC 对应

| AC | 实现位置 | 用例断言 |
|---|---|---|
| 1 六态转换全覆盖 + 覆盖率 ≥80% | `ALLOWED` + `_go()`；`pause/resume/markEnded/stop/onError` | 6 态全部真实到达；非法转换抛 `ILLEGAL_TRANSITION`；`player.js` line 96.74% / branch 81.54% |
| 2 链接过期自动续播，position 误差 ≤1 秒 | `onError()` → `_resumeAfterExpiry()`（refreshSource → play → seek 原位置，最多 2 次） | `drift ≤ 1`，`seek` 参数与出错位置 42.4s 差 ≤1；`attempt = 1`；重取链接失败两次后抛 `EXPIRY_RETRY_EXHAUSTED` 且状态 `error` |
| 3 上报失败落缓存，下次成功后补发并清空 | `reportProgress()` + `_cacheReport()` | 缓存 1 条 → 下次成功后先发本次 13 再补发 12 → store 清空；多条缓存时补发按写入顺序（10 → 20） |
| 4 external_embed 抛 EXTERNAL_HOSTED 且不调后台音频接口 | `play()` 首行 `hosting_mode === 'external_embed'` 分支 | 抛 `EXTERNAL_HOSTED`；`host.calls` 为空；状态仍 `idle`；`track` 仍 `null` |

## 过期判定的取舍（客户 AC 只写"模拟链接过期"，这里把判据摊开）

- 明确过期：业务侧过期标识（`ERR_LINK_EXPIRED` / 链接接口 401、403 / message 含 expired、expired token、失效、过期）→ 立即重取链接续播。
- 可疑失效：微信 `backgroundAudioManager` 的 10002（网络）、10004（格式）**不直接当"过期"**（10004 实为格式错误，误判会掩盖真实格式问题），
  而是先重取链接续播一次，成功即恢复，仍失败才落 `error` 态，避免把可恢复失效当终态。
- 重试上限：连续续播失败最多 2 次，用尽抛 `EXPIRY_RETRY_EXHAUSTED`；续播成功即清零，下一次过期重新享有 2 次额度。
- 判定函数的实测输出见 `docs/run/probe_semantics.log`（6 条输入 → 预期输出）。

## 原型边界（交付时的差异，说明清楚免得误判）

本分支是**逻辑原型**，证明的是 4 条 AC 对应的行为与断言，不是最终交付形态：

- 语言与位置：交付按统一技术约定落到 `miniprogram/services/podcast-player.ts` 单例（TypeScript 严格模式）；本分支为 Node CommonJS 以便直接跑测。
- 测试工具：交付用 jest + `wx` API mock（客户统一技术约定）；本分支用 Node 内置 test runner + `MockHost` adapter，断言内容一致、可逐条迁移。
- 本原型未含（属交付范围，不属本次原型断言范围）：`seek` / `setRate` / `next` / `prev` / `subscribe(listener)` 公开方法、`play(episode, startSec)` 的 startSec 入参、`currentEpisode` / `duration` / `playbackRate` / `queue` 属性、`title` / `epname` / `singer` / `coverImgUrl` 元数据写入、`requiredBackgroundModes: ["audio"]` 配置、每 15 秒与暂停时上报的定时器、`ended` 后按配置自动播下一期。

## 数据与保密

样例全为构造数据（`ep-1` / `ext-1` 等虚构 id），不含任何真实节目、真实个人信息或客户名称。
