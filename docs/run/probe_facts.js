const { Player } = require('/tmp/pkg2660/src/player');
class MockHost {
  constructor(){ this.calls=[]; this._pos=0; this.failReport=false; }
  async load(t){ this.calls.push(['load',t.id]); this._pos=0; }
  async play(){ this.calls.push(['play']); }
  async pause(){ this.calls.push(['pause']); }
  async stop(){ this.calls.push(['stop']); this._pos=0; }
  seek(s){ this.calls.push(['seek',s]); this._pos=s; }
  position(){ return this._pos; }
  async refreshSource(t){ this.calls.push(['refresh',t.id]); }
  async reportProgress(id,v){ this.calls.push(['report',id,v]); if(this.failReport) throw new Error('network'); }
}
const memStore=()=>{const m={};return{get:k=>m[k],set:(k,v)=>{m[k]=v;},remove:k=>{delete m[k];}};};
const T={id:'ep-1',source_kind:'rss_url'};
(async()=>{
  const h=new MockHost(), p=new Player(h,{retryStore:memStore()});
  await p.play(T); h._pos=42.4; await p.pause();
  h.calls.length=0;
  const r=await p.onError({code:10004,message:'media link expired'});
  console.log('AC2 drift=',r.drift,'position=',r.position,'refresh_calls=',h.calls.filter(c=>c[0]==='refresh').length,'seek_calls=',JSON.stringify(h.calls.filter(c=>c[0]==='seek')),'state=',p.state);

  const h2=new MockHost(), s2=memStore(), p2=new Player(h2,{retryStore:s2});
  await p2.play(T); h2._pos=12; h2.failReport=true;
  const r1=await p2.reportProgress(12);
  h2.failReport=false; h2.calls.length=0;
  const r2=await p2.reportProgress(13);
  console.log('AC3 cached=',r1.cached,'resent=',r2.resent,'seq=',JSON.stringify(h2.calls.filter(c=>c[0]==='report')),'store=',JSON.stringify(s2.get('player_report_retry')));

  const h3=new MockHost(), p3=new Player(h3,{retryStore:memStore()});
  let code=null; try{ await p3.play({id:'ext-1',source_kind:'external_embed'}); }catch(e){ code=e.code; }
  console.log('AC4 code=',code,'host_calls=',h3.calls.length,'state=',p3.state,'track=',p3.track);
})();
