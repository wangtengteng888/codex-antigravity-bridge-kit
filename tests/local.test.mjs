import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {readMcp,waitForRuntime} from '../runtime.mjs';

test('first launch: zero bytes, whitespace, missing and UTF8 BOM',t=>{
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'bridge-config-'));
  const file=path.join(dir,'mcp.json');
  t.after(()=>{fs.unlinkSync(file);fs.rmdirSync(dir)});
  assert.deepEqual(readMcp(file),{});
  for(const s of ['', ' \n', '\ufeff', '\ufeff{}']){
    fs.writeFileSync(file,s);
    assert.deepEqual(readMcp(file),{});
    assert.equal(fs.readFileSync(file,'utf8'),s);
  }
});
test('invalid configuration is not overwritten or ignored',t=>{
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'bridge-config-'));
  const file=path.join(dir,'mcp.json');
  t.after(()=>{fs.unlinkSync(file);fs.rmdirSync(dir)});
  for(const s of ['{bad', 'null','[]','{"mcpServers":[]}' ]){
    fs.writeFileSync(file,s);
    assert.throws(()=>readMcp(file),{code:'MCP_CONFIG_INVALID_JSON'});
    assert.equal(fs.readFileSync(file,'utf8'),s);
  }
});
test('new desktop services get a bounded startup interval',async()=>{
  let now=0, calls=0;
  const check=()=>({issues:++calls===1?['UNVERIFIED_HOST:relay','NOT_RUNNING:relay']:[]});
  const r=await waitForRuntime(check,10,()=>now,async ms=>{now+=ms});
  assert.deepEqual(r.issues,[]);
  assert.equal(calls,2);
  assert.equal(now,2500);
});
test('a detached service never substitutes for a desktop host',async()=>{
  let now=0;
  const r=await waitForRuntime(()=>({issues:['UNVERIFIED_HOST:relay','NOT_RUNNING:relay']}),
    3,()=>now,async ms=>{now+=ms});
  assert.equal(now,3000);
  assert.deepEqual(r.issues,['UNVERIFIED_HOST:relay','NOT_RUNNING:relay','RELOAD_DEFERRED_TIMEOUT']);
});
