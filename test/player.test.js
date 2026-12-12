'use strict';
/**
 * 2660 单测：对应客户 4 条 AC
 *   AC1 6 种状态转换全覆盖 + 覆盖率 ≥80%
 *   AC2 链接过期自动续播，position 误差 ≤1s
 *   AC3 进度上报失败落缓存，下次成功后补发并清空
 *   AC4 external_embed 调 play 抛 EXTERNAL_HOSTED 且不调用后台音频接口
 */
const test = require('node:test');
const assert = require('node:assert');
const { Player, PlayerError, STATES, ALLOWED, getPlayer } = require('../src/player');

class MockHost {
  constructor() {
    this.calls = [];
    this._pos = 0;
    this.failReport = false;
  }
  async load(t) { this.calls.push(['load', t.id]); if (this.onLoad) this.onLoad(); this._pos = 0; }
  async play() { this.calls.push(['play']); }
  async pause() { this.calls.push(['pause']); }
  async stop() { this.calls.push(['stop']); this._pos = 0; }
  seek(s) { this.calls.push(['seek', s]); this._pos = s; }
  position() { return this._pos; }
  async refreshSource(t) { this.calls.push(['refresh', t.id]); }
  async reportProgress(id, v) {
    this.calls.push(['report', id, v]);
    if (this.failReport) throw new Error('network');
  }
}

const memStore = () => {
  const m = {};
  return { get: (k) => m[k], set: (k, v) => { m[k] = v; }, remove: (k) => { delete m[k]; }, dump: () => m };
};

const TRACK = { id: 'ep-1', hosting_mode: 'rss_url' };

test('AC1 六态转换全覆盖，非法转换被拒', async () => {
  const host = new MockHost();
  const p = new Player(host, { retryStore: memStore() });
  const seen = new Set();
  host.onLoad = () => seen.add(p.state);   // 记录 loading 这一瞬态

  assert.strictEqual(p.state, 'idle');
  seen.add(p.state);
  await p.play(TRACK);            // idle -> loading -> playing
  seen.add(p.state);
  await p.pause();                // playing -> paused
  seen.add(p.state);
  await p.resume();               // paused -> playing
  await p.markEnded();            // playing -> ended
  seen.add(p.state);
  await p.play(TRACK);            // ended -> loading -> playing
  await p.stop();                 // playing -> paused -> idle
  seen.add(p.state);
  await p.play(TRACK);
  await assert.rejects(() => p.onError({ code: 500 }), (e) => e.code === 500); // playing -> error（非过期错误）
  seen.add(p.state);

  assert.deepStrictEqual([...seen].sort(), [...STATES].sort(), '6 个状态都必须真实到达');
  assert.strictEqual(seen.size, 6);

  // 转换表本身自洽：每个状态至少有一条出边
  for (const s of STATES) assert.ok(ALLOWED[s] && ALLOWED[s].length > 0, s + ' 无出边');

  // 非法转换必须抛
  const q = new Player(new MockHost());
  await assert.rejects(() => q.pause(), (e) => e.code === 'ILLEGAL_TRANSITION');
  await assert.rejects(() => q.resume(), (e) => e.code === 'ILLEGAL_TRANSITION');
  assert.throws(() => q.markEnded(), (e) => e.code === 'ILLEGAL_TRANSITION');  // 同步方法用 throws
  // 每个状态对都可枚举（隐性要求：表里没有哑状态）
  assert.strictEqual(Object.keys(ALLOWED).length, 6);
});

test('AC2 播放链接过期后自动续播，position 误差 ≤1 秒', async () => {
  const host = new MockHost();
  const p = new Player(host, { retryStore: memStore() });
  await p.play(TRACK);
  host._pos = 42.4;               // 播到 42.4 秒时链接过期
  await p.pause();
  const r = await p.onError({ code: 'ERR_LINK_EXPIRED', message: 'media link expired' });

  assert.strictEqual(r.resumed, true);
  assert.strictEqual(r.attempt, 1);
  assert.ok(r.drift <= 1, '续播位置误差 ' + r.drift + 's 超过 1s');
  assert.ok(Math.abs(p.position - 42.4) <= 1);
  assert.ok(host.calls.some((c) => c[0] === 'refresh'), '必须重新取临时地址');
  assert.ok(host.calls.some((c) => c[0] === 'seek' && Math.abs(c[1] - 42.4) <= 1), '必须 seek 回出错位置');
  assert.strictEqual(p.state, 'playing');

  // 微信侧 10002/10004 按"可疑失效"同样走续播，不直接落 error
  host._pos = 88;
  const r2 = await p.onError({ errCode: 10004, message: 'unsupported format' });
  assert.strictEqual(r2.resumed, true);
  assert.ok(r2.drift <= 1);

  // 重试上限：最多 2 次，用尽即报 EXPIRY_RETRY_EXHAUSTED 并落 error
  const h2 = new MockHost();
  const p2 = new Player(h2, { retryStore: memStore() });
  await p2.play(TRACK);
  h2._pos = 30;
  let attempts = 0;
  h2.refreshSource = async () => { attempts += 1; throw new Error('link api 500'); };
  await assert.rejects(() => p2.onError({ code: 403 }), (e) => e.code === 'EXPIRY_RETRY_EXHAUSTED');
  assert.strictEqual(attempts, 2, '重取链接只能 2 次');
  assert.strictEqual(p2.state, 'error');
});

test('AC3 上报失败落缓存，下次成功后补发并清空', async () => {
  const store = memStore();
  const host = new MockHost();
  const p = new Player(host, { retryStore: store });
  await p.play(TRACK);
  host._pos = 12;

  host.failReport = true;
  const r1 = await p.reportProgress(12);
  assert.strictEqual(r1.ok, false);
  assert.strictEqual(r1.cached, 1);
  assert.strictEqual(store.get('player_report_retry').length, 1);

  host.failReport = false;
  host.calls.length = 0;
  const r2 = await p.reportProgress(13);
  assert.strictEqual(r2.ok, true);
  assert.strictEqual(r2.resent, 1);
  assert.deepStrictEqual(host.calls.filter((c) => c[0] === 'report'), [
    ['report', TRACK.id, 13],   // 本次
    ['report', TRACK.id, 12],   // 补发
  ]);
  assert.deepStrictEqual(store.get('player_report_retry'), [], '补发成功后必须清空');
});

test('AC4 external_embed 抛 EXTERNAL_HOSTED 且不碰后台音频接口', async () => {
  const host = new MockHost();
  const p = new Player(host, { retryStore: memStore() });
  await assert.rejects(
    () => p.play({ id: 'ext-1', hosting_mode: 'external_embed' }),
    (e) => e instanceof PlayerError && e.code === 'EXTERNAL_HOSTED'
  );
  assert.deepStrictEqual(host.calls, [], '不得调用 load/play 等后台音频接口');
  assert.strictEqual(p.state, 'idle');
  assert.strictEqual(p.track, null);
});

test('附加：防御性分支（单例、无缓存接口、多条目补发顺序、非法入参）', async () => {
  // 单例：同一实例
  const h = new MockHost();
  const s1 = getPlayer(h, { retryStore: memStore() });
  const s2 = getPlayer(new MockHost());
  assert.strictEqual(s1, s2, 'getPlayer 必须返回同一单例');

  // 缺 host / 缺 track
  assert.throws(() => new Player(null), (e) => e.code === 'NO_HOST');
  await assert.rejects(() => s1.play({ id: '' }), (e) => e.code === 'INVALID_TRACK');

  // 无本地缓存接口时上报失败必须显式报错，不得静默丢数据
  const p = new Player(new MockHost());
  await p.play(TRACK);
  p.host.failReport = true;
  await assert.rejects(() => p.reportProgress(5), (e) => e.code === 'NO_RETRY_STORE');

  // 多条缓存：本次先发，补发按写入顺序（旧→新），成功后清空
  const store = memStore();
  const host = new MockHost();
  const q = new Player(host, { retryStore: store });
  await q.play(TRACK);
  host.failReport = true;
  await q.reportProgress(10);
  await q.reportProgress(20);
  assert.strictEqual(store.get('player_report_retry').length, 2);
  host.failReport = false;
  host.calls.length = 0;
  const r = await q.reportProgress(30);
  assert.strictEqual(r.resent, 2);
  assert.deepStrictEqual(host.calls.filter((c) => c[0] === 'report'), [
    ['report', TRACK.id, 30],
    ['report', TRACK.id, 10],
    ['report', TRACK.id, 20],
  ]);
  assert.deepStrictEqual(store.get('player_report_retry'), []);
});
