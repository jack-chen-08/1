# 六态转换图（2660 播放器状态机）

状态：`idle / loading / playing / paused / ended / error`。所有对外方法只经 `_go()` 迁移，转换表外的迁移一律抛
`ILLEGAL_TRANSITION`（例：`idle` 直接 `pause()`、`idle` 直接 `resume()`）。

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> loading: play(track)
    loading --> playing: host.load + host.play 成功
    loading --> error: load/play 抛错
    loading --> idle: stop()
    playing --> paused: pause()
    playing --> ended: markEnded()（播放自然结束）
    playing --> error: onError(非过期错误)
    playing --> loading: onError(10004 链接过期) → 续播
    paused --> playing: resume()
    paused --> ended: markEnded()
    paused --> idle: stop()
    paused --> error: onError(非过期错误)
    ended --> loading: play(track) / 按配置自动下一期
    ended --> idle: stop()
    error --> loading: 重新 play(track)
    error --> idle: stop()
```

## 转换表（源码 `ALLOWED`，`src/player.js`）

| 当前态 | 允许迁移到 |
|---|---|
| idle | loading |
| loading | playing / error / idle |
| playing | paused / ended / error / loading |
| paused | playing / ended / idle / error |
| ended | loading / idle |
| error | loading / idle |

## 硬拒绝（不进状态机）

`play()` 首行判断 `track.source_kind === 'external_embed'` → 直接抛 `EXTERNAL_HOSTED`，不触碰任何后台音频接口，状态保持 `idle`（AC4）。
