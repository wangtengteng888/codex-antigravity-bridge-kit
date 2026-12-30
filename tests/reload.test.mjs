import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { registerHooks } from 'node:module';
import { pathToFileURL } from 'node:url';
const src=process.env.BRIDGE_SRC;
const file='mcp-supervisor.mjs', url=pathToFileURL(path.join(src,file));
const hooks=registerHooks({load(key,ctx,next) {
  if(key===url.href && !process.env.TEST_BASELINE)
    return {shortCircuit:true,format:'module',source:fs.readFileSync(new URL('../'+file,import.meta.url),'utf8')};
  return next(key,ctx);
}});
const {reloadMetrics, retryDelay}=await import(url);
hooks.deregister();
const control=await import(pathToFileURL(path.join(src,'reload-control.mjs')));
const sample={started:100,id:'private',payload:'sensitive'};
test('pending requests classified, anonymous, no eviction on timeout',()=>{
 const client=new Map([[1,sample]]), reverse=new Map([[2,{...sample,started:200}]]);
 const info=reloadMetrics(client,reverse,0,121000);
 assert.deepEqual(info,{client:1,reverse:1,oldestMs:120900,waitingMs:121000,timedOut:true});
 assert.equal(client.size,1);assert.equal(reverse.size,1);
 reverse.clear();assert.equal(reloadMetrics(client,reverse,null,1000).reverse,0);
 client.clear();assert.equal(reloadMetrics(client,reverse,null,1000).oldestMs,0);
});
test('retry backoff bounded, repeated failures cannot spin',()=>{
 assert.equal(retryDelay(1),5000);assert.ok(retryDelay(4)>=30000);assert.equal(retryDelay(99),120000);
});
test('active calls block quiesce, failed restore rolls back without replay',async()=>{
 const env={CODEX_BRIDGE_WORKER:'1'},channel={send(){}};
 let runs=0,released=0;
 const old=control.createReloadControl({entry:'antigravity-outbound-bridge.mjs',env,channel,resume(){released++}});
 const next=control.createReloadControl({entry:'antigravity-outbound-bridge.mjs',env:{...env,CODEX_BRIDGE_STAGED:'1'},channel,restore(){throw Error('invalid fixture')}});
 const gate=Promise.withResolvers();
 const active=old.run(async()=>{runs++;await gate.promise});
 assert.equal((await old.control('inspect')).reloadable,false);
 await assert.rejects(old.control('quiesce'));
 gate.resolve();await active;
 const state=await old.control('quiesce');
 await assert.rejects(next.control('restore',state.state),/invalid fixture/);
 await old.control('resume');
 assert.equal((await old.control('inspect')).reloadable,true);
 assert.equal(runs,1);assert.equal(released,1);
});

const {waitForRuntime}=await import('../runtime.mjs');
test('stop active polling on deadline without signal or retry',async()=>{
 let time=0,calls=0;
 const check=()=>{calls++;return {issues:['STALE_ENTRY:outbound']}};
 const result=await waitForRuntime(check,6,()=>time,async ms=>time+=ms);
 assert.equal(time,6000);assert.equal(calls,3);
 assert.ok(result.issues.includes('RELOAD_DEFERRED_TIMEOUT'));
 await assert.rejects(waitForRuntime(check,121));
});
test('stop on permission or identity issue; never assume reloaded PID',async()=>{
 let calls=0;
 const check=()=>({issues:[++calls===1?'STALE_ENTRY:outbound':'NATIVE_PID_MISMATCH:outbound']});
 assert.deepEqual((await waitForRuntime(check,60,()=>0,async()=>{})).issues,['NATIVE_PID_MISMATCH:outbound']);
 assert.equal(calls,2);
});
test('failed quiescence after race resumes without state export', async()=>{
 let busy=false,exported=0;
 const c=control.createReloadControl({entry:'antigravity-outbound-bridge.mjs',env:{CODEX_BRIDGE_WORKER:'1'},
  channel:{send(){}},inspect:()=>busy?'still active':null,quiesce:()=>{busy=true},resume:()=>{busy=false},
  exportState:()=>{exported++;return {}}});
 await assert.rejects(c.control('quiesce'),/still active/);
 await c.control('resume');
 assert.equal(exported,0);assert.equal(c.inspect().reloadable,true);
});

// Run the actual supervisor dispatch and response handlers with synthetic transports.
function transport() {
 const code=fs.readFileSync(new URL('../'+file,import.meta.url),'utf8');
 function section(first,last) {
   const a=code.indexOf(first), b=code.indexOf(last,a);
   assert.ok(a>=0 && b>a);return code.slice(a,b);
 }
 const f=Function('reloadMetrics', `
   let stopping=false, switching=false, failure=null, sequence=0, preparing=null;
   const log=()=>{}, canRecover=()=>false, currentTools=[],connectedTools=[];
   const reverse=new Map(), requests=new Map(), queue=[], incoming=[], outgoing=[];
   const idKey=JSON.stringify, hasId=m=>Object.hasOwn(m,'id');
   const active={clientPending:new Map(),write:m=>incoming.push(m)};
   const output=m=>outgoing.push(m), errorMessage=(id,message,meta)=>({id,meta});
   ${section('  const handlers = {','  const spawn = (release, routing)')}
   ${section('  const dispatch = (message)','  let pruneTimer')}
   return {active,requests,reverse,incoming,outgoing,dispatch,handlers};
 `);
 return f(reloadMetrics);
}
test('cancelling one request preserves other unacknowledged calls',()=>{
 const x=transport();
 for(const id of [10,20]) x.dispatch({method:'tools/call',id});
 x.dispatch({method:'notifications/cancelled',params:{requestId:10}});
 assert.equal(x.active.clientPending.size,1);
 assert.equal(x.requests.size,1);
 assert.equal(x.incoming.at(-1).params.requestId,x.incoming[0].id);
});
test('worker cancellation and client response only settle their own reverse request',()=>{
 const x=transport();
 for(const id of [1,2]) x.handlers.message(x.active,{id,method:'roots/list'});
 x.handlers.message(x.active,{method:'notifications/cancelled',params:{requestId:1}});
 assert.equal(x.reverse.size,1);
 x.dispatch({id:x.outgoing[1].id,result:{}});
 assert.equal(x.reverse.size,0);assert.equal(x.incoming.at(-1).id,2);
});
test('exit cleans both maps, never replays a possibly sent delivery',()=>{
 const x=transport();
 x.dispatch({method:'tools/call',id:1,params:{name:'create_agent_task'}});
 x.handlers.message(x.active,{method:'roots/list',id:2});
 x.handlers.exit(x.active,new Error('fixture disconnect'));
 assert.equal(x.active.clientPending.size+x.requests.size+x.reverse.size,0);
 assert.equal(x.incoming.length,1);
 assert.equal(x.outgoing.at(-1).meta.deliveryState,'unknown');
});
