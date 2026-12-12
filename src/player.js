'use strict';
/**
 * 2660 小程序全局播放器服务 —— 状态机 + 后台音频封装 + 播放队列
 * 说明：宿主（wx.getBackgroundAudioManager）通过 adapter 注入，便于在 Node 下单测。
 * 状态：idle / loading / playing / paused / ended / error（6 态，转换表显式声明）
 */
const STATES = ['idle', 'loading', 'playing', 'paused', 'ended', 'error'];

const ALLOWED = {
  idle: ['loading'],
  loading: ['playing', 'error', 'idle'],
  playing: ['paused', 'ended', 'error', 'loading'],
  paused: ['playing', 'ended', 'idle', 'error'],
  ended: ['loading', 'idle'],
  error: ['loading', 'idle'],
};

const STORE_KEY = 'player_report_retry';
const MAX_EXPIRY_RETRIES = 2;

class PlayerError extends Error {
  constructor(code, msg) {
    super(msg || code);
    this.name = 'PlayerError';
    this.code = code;
  }
}

// 过期判定：优先认业务侧过期标识（播放链接接口 401/403、ERR_LINK_EXPIRED、message 含 expired/过期），
// 不把微信侧 10004（格式错误）当成"过期"——那是误判，会掩盖真实格式问题。
const EXPIRY_CODES = new Set(['ERR_LINK_EXPIRED', 'LINK_EXPIRED', 'EXPIRED', 401, 403]);

function isLinkExpired(err) {
  if (!err) return false;
  const code = err.code ?? err.errCode;
  if (EXPIRY_CODES.has(code)) return true;
  return /expired|expire|失效|过期|token.{0,4}invalid/i.test(String(err.message || ''));
}

// 微信侧 10002（网络）/10004（格式）：可能掩盖"链接失效"，按可疑失效处理——先重取链接续播，
// 仍失败才落 error，避免把可恢复失效当终态。
function isSuspectExpiry(err) {
  const code = err && (err.code ?? err.errCode);
  return code === 10002 || code === 10004;
}

class Player {
  constructor(host, opts = {}) {
    if (!host) throw new PlayerError('NO_HOST', '需要后台音频 adapter');
    this.host = host;
    this.retryStore = opts.retryStore || null;
    this.state = 'idle';
    this.track = null;
    this.position = 0;
    this.expiryRetries = 0;
  }

  _go(next) {
    const allowed = ALLOWED[this.state] || [];
    if (!allowed.includes(next)) {
      throw new PlayerError('ILLEGAL_TRANSITION', `${this.state} -> ${next}`);
    }
    this.state = next;
    return this.state;
  }

  _toLoading() {
    if ((ALLOWED[this.state] || []).includes('loading')) return this._go('loading');
    this._go('idle');
    return this._go('loading');
  }

  _syncPosition() {
    if (typeof this.host.position === 'function') {
      const p = this.host.position();
      if (Number.isFinite(p)) this.position = p;
    }
    return this.position;
  }

  async play(track) {
    if (!track || !track.id) throw new PlayerError('INVALID_TRACK');
    const mode = track.hosting_mode || track.source_kind;
    if (mode === 'external_embed') {
      // 外链节目由宿主容器播放：立即拒绝，且不得触碰后台音频通道
      throw new PlayerError('EXTERNAL_HOSTED', 'external_embed 不走后台音频');
    }
    this.track = track;
    this._toLoading();
    try {
      await this.host.load(track);
      await this.host.play();
      this.position = 0;
      this._go('playing');
      return this.state;
    } catch (e) {
      this._go('error');
      throw e;
    }
  }

  async pause() {
    if (this.state !== 'playing') throw new PlayerError('ILLEGAL_TRANSITION', '仅 playing 可暂停');
    await this.host.pause();
    this._syncPosition();
    this._go('paused');
    return this.state;
  }

  async resume() {
    if (this.state !== 'paused') throw new PlayerError('ILLEGAL_TRANSITION', '仅 paused 可续播');
    await this.host.play();
    this._go('playing');
    return this.state;
  }

  async stop() {
    if (typeof this.host.stop === 'function') await this.host.stop();
    this.position = 0;
    if ((ALLOWED[this.state] || []).includes('idle')) this._go('idle');
    else {
      this._go('paused');
      this._go('idle');
    }
    this.track = null;
    return this.state;
  }

  markEnded() {
    this._syncPosition();
    return this._go('ended');
  }

  /** 播放器错误回调：链接过期自动续播，位置从出错处接着走（误差 ≤1s） */
  async onError(err) {
    this._syncPosition();
    if (isLinkExpired(err)) return this._resumeAfterExpiry();
    if (isSuspectExpiry(err)) return this._resumeAfterExpiry(err);
    if (this.state !== 'error') this._go('error');
    throw err;
  }

  /** 重取播放链接并从原位置续播；最多重试 2 次，用尽后落 error 态并抛出重试耗尽 */
  async _resumeAfterExpiry(cause) {
    if (!this.track) throw new PlayerError('NO_TRACK');
    if (this.expiryRetries >= MAX_EXPIRY_RETRIES) {
      if (this.state !== 'error') this._go('error');
      throw new PlayerError('EXPIRY_RETRY_EXHAUSTED', '续播重试已达 ' + MAX_EXPIRY_RETRIES + ' 次');
    }
    this.expiryRetries += 1;
    const at = this.position;
    this._toLoading();
    try {
      if (typeof this.host.refreshSource === 'function') await this.host.refreshSource(this.track);
      else await this.host.load(this.track);
      await this.host.play();
      if (typeof this.host.seek === 'function') this.host.seek(at);
      this._syncPosition();
      this._go('playing');
      const attempt = this.expiryRetries;
      this.expiryRetries = 0;   // 续播成功即清零：下一次过期重新享有 2 次额度
      return { resumed: true, position: this.position, drift: Math.abs(this.position - at), attempt, cause };
    } catch (e) {
      if (this.expiryRetries >= MAX_EXPIRY_RETRIES) {
        this._go('error');
        throw new PlayerError('EXPIRY_RETRY_EXHAUSTED', '续播重试已达 ' + MAX_EXPIRY_RETRIES + ' 次');
      }
      return this._resumeAfterExpiry(cause);   // 未用尽额度：再取一次链接
    }
  }

  _pending() {
    if (!this.retryStore) return [];
    const list = this.retryStore.get(STORE_KEY);
    return Array.isArray(list) ? list : [];
  }

  _cacheReport(item) {
    if (!this.retryStore) throw new PlayerError('NO_RETRY_STORE', '缺本地缓存接口');
    const list = this._pending();
    list.push(item);
    this.retryStore.set(STORE_KEY, list);
    return list.length;
  }

  /** 进度上报：失败落本地缓存；下次成功后先把缓存补发并清空 */
  async reportProgress(value) {
    const v = Number.isFinite(value) ? value : Math.round(this._syncPosition());
    const trackId = this.track && this.track.id;
    try {
      await this.host.reportProgress(trackId, v);
    } catch (e) {
      const n = this._cacheReport({ trackId, value: v, at: Date.now() });
      return { ok: false, cached: n };
    }
    const pending = this._pending();
    let resent = 0;
    for (const it of pending) {
      await this.host.reportProgress(it.trackId, it.value);
      resent += 1;
    }
    if (this.retryStore && pending.length) this.retryStore.set(STORE_KEY, []);
    return { ok: true, resent };
  }
}

// 单例：全局唯一播放通道，各页面 / 迷你播放器共用同一实例
let _singleton = null;
function getPlayer(host, opts) {
  if (!_singleton) _singleton = new Player(host, opts);
  return _singleton;
}

module.exports = { Player, PlayerError, STATES, ALLOWED, STORE_KEY, MAX_EXPIRY_RETRIES,
  isLinkExpired, isSuspectExpiry, getPlayer };
