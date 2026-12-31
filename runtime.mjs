import fs from "node:fs";
import path from "node:path";
import os from "node:os";

import {execFileSync} from "node:child_process";
import {fileURLToPath,pathToFileURL} from "node:url";

import {inventory, sameFile as safeEqual, roles} from "./inventory.mjs";
export {inventory};
const norm=x=>path.resolve(x).toLowerCase();
const expected=["antigravity-bridge.mjs","antigravity-outbound-targets.mjs"];
const ps=String.raw`$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$rows=@()
$hosts=@()
Get-CimInstance Win32_Process -Property ProcessId,ParentProcessId,Name,CreationDate,SessionId,CommandLine,ExecutablePath | ForEach-Object {
  if ($_.CreationDate) {
    $p=@{pid=$_.ProcessId;parent=$_.ParentProcessId;name=$_.Name;session=$_.SessionId;start=$_.CreationDate.ToUniversalTime().ToString('o')}
    if ($_.Name -eq 'mcp-supervisor.exe' -or $_.Name -eq 'node.exe' -and $_.CommandLine -match '(mcp-supervisor|antigravity-bridge|antigravity-outbound-bridge|native-relay-companion|antigravity-sidecar)\.mjs') {
      $p.cmd=$_.CommandLine
      $rows+=$p
    } else {
      $p.desktop=($_.ExecutablePath -match '\\OpenAI\.Codex_[^\\]+\\app\\Codex\.exe$')
      $hosts+=$p
    }
  }
}
[pscustomobject]@{rows=$rows;hosts=$hosts;path=([Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User'))}|ConvertTo-Json -Depth 4 -Compress`;
export function inspectGit(api,project,env) {
  try {
    const repo=api.repositoryBinding(project,{env,strict:true});
    return !repo?"not_git":repo.worktrees.some(w=>norm(w.path)===norm(repo.top.path))?"verified":"unregistered";
  } catch(e) {return e.cause?.code==="ENOENT"?"missing_git":"identity_failed"}
}

export async function waitForRuntime(check, seconds, clock=Date.now,
  pause=ms=>new Promise(resolve=>setTimeout(resolve,ms))) {
  if (!Number.isInteger(seconds) || seconds<0 || seconds>120) throw Error("Invalid wait");
  const end=clock()+seconds*1000;
  for (;;) {
    const result=check();
    if (!seconds || !result.issues.length ||
        result.issues.some(x=>! /^(STALE_ENTRY|WORKER_MISSING_OR_AMBIGUOUS|RELOAD_REQUIRED|NOT_RUNNING|UNVERIFIED_HOST):/.test(x))) return result;
    const left=end-clock();
    if (left<=0) return {...result,issues:[...result.issues,"RELOAD_DEFERRED_TIMEOUT"]};
    await pause(Math.min(2500,left));
    if(clock()>=end) return {...result,issues:[...result.issues,"RELOAD_DEFERRED_TIMEOUT"]};
  }
}

export function readMcp(file) {
  let raw;
  try { raw=fs.readFileSync(file,"utf8").replace(/^\uFEFF/,"").trim(); }
  catch(e) { if (e.code==="ENOENT") return {}; throw e; }
  if (!raw) return {};
  try {
    const value=JSON.parse(raw);
    if (!value || typeof value!=="object" || Array.isArray(value)) throw Error();
    if (value.mcpServers!==undefined && (!value.mcpServers || typeof value.mcpServers!=="object" || Array.isArray(value.mcpServers))) throw Error();
    return value;
  } catch { throw Object.assign(Error(), {code:"MCP_CONFIG_INVALID_JSON"}); }
}

async function main(){
  const [install,project,...args]=process.argv.slice(2);
  const pins={};
  let wait=0;
  for(const arg of args){
    if (/^--wait-sec=\d+$/.test(arg)) { wait=Number(arg.split("=")[1]); continue; }
    const m=/^--pin=([a-z-]+):(\d+):(\d+)$/.exec(arg);
    if(!m || !roles.includes(m[1]) || Object.hasOwn(pins,m[1]))throw Error("Invalid pin");
    pins[m[1]]=[Number(m[2]),Number(m[3])];
  }
  if(process.platform!=="win32"||![install,project].every(v=>v&&path.isAbsolute(v)&&fs.statSync(v).isDirectory()))throw Error("Usage: node runtime.mjs INSTALL PROJECT (Windows absolute directories)");
  const src=path.join(install,"node_modules/@minhspark/codex-mcp-bridge/src");
  const api=await import(pathToFileURL(path.join(src,"project-policy.mjs")));
  const result=await waitForRuntime(()=>{
  const issues=[],warnings=[];
  const file=path.join(os.homedir(),".gemini/config/mcp_config.json");
  const config=readMcp(file);
  const agent=config.mcpServers?.["agent-bridge"];
  if(!agent)issues.push("NO_AGENT_BRIDGE");
  if(expected.some(f=>!safeEqual(path.join(src,f),fileURLToPath(new URL(f,import.meta.url)))))issues.push("SOURCE_MISMATCH");
  const sys=path.join(process.env.SystemRoot,"System32/WindowsPowerShell/v1.0/powershell.exe");
  const inv=JSON.parse(execFileSync(sys,["-NoProfile","-NonInteractive","-Command",ps],{encoding:"utf8",windowsHide:true,timeout:30000}).replace(/^\uFEFF/,""));
  const records=inventory(inv.rows,src,issues,{hosts:inv.hosts,warnings,pins});
  const configTime=fs.statSync(file,{throwIfNoEntry:false})?.mtimeMs??0;
  for(const r of records)if(r.host!=="cli" && r.role==="antigravity-outbound-bridge" && (r.supervisor||r.local) &&
    Date.parse(r.start)<configTime)issues.push("RECHECK_MCP_CONFIG:"+r.role);
  const base=Object.fromEntries(Object.entries(process.env).filter(([k])=>k.toUpperCase()!=="PATH"));
  const paths=Object.entries(agent?.env??{}).filter(([k])=>k.toUpperCase()==="PATH");
  if(paths.length>1)issues.push("AMBIGUOUS_AGENT_PATH");
  const git={caller:inspectGit(api,project,process.env),agentEstimate:inspectGit(api,project,{...base,Path:paths[0]?.[1]??inv.path})};
  for(const [key,state] of Object.entries(git))if(!["verified","not_git"].includes(state))issues.push(key+":"+state);
  return {scope:"process_files_and_estimated_path_only",git,records,issues:[...new Set(issues)],warnings:[...new Set(warnings)],paired:Object.keys(pins)};
  },wait);
  if(result.issues.some(x=>/^(NOT_RUNNING|UNVERIFIED_HOST):/.test(x)))
    result.nextAction="Check desktop ownership and MCP registration. After idle, reopen affected clients normally and recheck. Never force quit or resend.";
  console.log(JSON.stringify(result,null,2));
  if(result.issues.length)process.exitCode=2;
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main().catch(e=>{console.error("RUNTIME_CHECK_FAILED",e.code??e.name);process.exitCode=2});
