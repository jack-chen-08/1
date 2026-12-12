
const { isLinkExpired, isSuspectExpiry } = require('../../src/player');
const cases = [
  ['业务过期码 ERR_LINK_EXPIRED', { code: 'ERR_LINK_EXPIRED' }, isLinkExpired],
  ['链接接口 403', { code: 403 }, isLinkExpired],
  ['message 含 expired', { errCode: 10002, message: 'token expired' }, isLinkExpired],
  ['微信 10004(格式) 不作为过期', { errCode: 10004 }, isLinkExpired],
  ['微信 10004 作为可疑失效', { errCode: 10004 }, isSuspectExpiry],
  ['微信 10002 作为可疑失效', { errCode: 10002 }, isSuspectExpiry],
];
for (const [name, err, fn] of cases) console.log('# ' + name + ' => ' + fn(err));
