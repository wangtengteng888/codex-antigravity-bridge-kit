import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';

export const roles = ['antigravity-bridge','native-relay-companion','antigravity-outbound-bridge','antigravity-sidecar'];
const family = role => roles.indexOf(role) < 2 ? 'codex' : 'antigravity';
const norm = p => path.resolve(p).toLowerCase();
const hash = p => createHash('sha256').update(fs.readFileSync(p)).digest('hex');
export function sameFile(a,b) {
  try { return hash(a) === hash(b); } catch { return false; }
}

// Split the Windows command line without expanding environment variables or executing it.
function args(cmd) {
  const words = [];
  let token = '', quoted = false, slashes = 0, started = false;
  for (const c of cmd + ' ') {
    if (c === '\\') { slashes++; started = true; continue; }
    if (c === '"') {
      token += '\\'.repeat(Math.floor(slashes / 2));
      if (slashes % 2) token += '"'; else quoted = !quoted;
      slashes = 0; started = true; continue;
    }
    token += '\\'.repeat(slashes); slashes = 0;
    if (/\s/.test(c) && !quoted) {
      if (started) words.push(token);
      started = false; token = '';
    } else { token += c; started = true; }
  }
  return quoted ? [] : words;
}

function invocation(cmd) {
  const a = args(cmd);
  let i = 1;
  const value = /^(?:--import|--require|-r|--loader|--experimental-loader|--max-old-space-size)$/;
  for (; i<a.length && a[i].startsWith('-'); i++) {
    if (a[i] === '--') { i++; break; }
    if (value.test(a[i])) { if (!a[++i]) return; continue; }
    if (/^--(?:import|require|loader|experimental-loader|max-old-space-size)=.+$/.test(a[i])) continue;
    if (!['--no-warnings','--no-deprecation','--enable-source-maps','--trace-warnings'].includes(a[i])) return;
  }
  const entry = a[i];
  if (!entry || !path.isAbsolute(entry)) return;
  const supervisor = path.basename(entry) === 'mcp-supervisor.mjs';
  const script = supervisor ? a[i+1] : path.basename(entry);
  if (!script?.endsWith('.mjs')) return;
  const native = path.basename(a[0]).toLowerCase()==='mcp-supervisor.exe';
  if (native && (!supervisor || !a[i+2] || !path.isAbsolute(a[i+2]) ||
      !/^(node|cua_node)\.exe$/i.test(path.basename(a[i+2])))) return;
  if (a.length !== i + (native ? 3 : supervisor ? 2 : 1)) return;
  const role = script.slice(0,-4);
  if (roles.includes(role)) return {role,supervisor,dir:path.dirname(entry)};
}

function owner(row, table) {
  const seen = new Set();
  let child = row;
  while (child.parent && !seen.has(child.pid) && seen.size < 32) {
    seen.add(child.pid);
    const parent = table.get(child.parent);
    if (!parent || !(Date.parse(parent.start) <= Date.parse(child.start)) ||
        !Number.isInteger(child.session) || parent.session !== child.session) break;
    const name = parent.name?.toLowerCase();
    if (name === 'agy.exe') return {host:'cli',root:parent.pid};
    if (name === 'antigravity.exe') return {host:'antigravity',root:parent.pid};
    if (name === 'chatgpt.exe' || (name === 'codex.exe' && parent.desktop === true))
      return {host:'codex',root:parent.pid};
    child = parent;
  }
  return {host:'unresolved',root:null};
}

export function inventory(rows,src,issues,{hosts=[],warnings=[],pins={}}={}) {
  const table = new Map(), records = [];
  for (const row of [...hosts,...rows]) {
    if (table.has(row.pid)) issues.push('DUPLICATE_PID');
    table.set(row.pid,row);
  }
  for (const row of rows) {
    const tag = owner(row,table);
    const errors = tag.host === 'cli' ? warnings : issues;
    const app = invocation(row.cmd);
    if (!app) { errors.push('UNRESOLVED_INVOCATION'); continue; }
    const {role,supervisor,dir} = app;
    if (tag.host !== 'cli' && tag.host !== family(role)) errors.push('UNVERIFIED_HOST:'+role);
    const local = norm(dir) === norm(src);
    const snapshot = /^[0-9a-f]{64}$/i.test(path.basename(path.dirname(dir)));
    const files = [role+'.mjs'];
    if (role === roles[2]) files.push('antigravity-outbound-targets.mjs');
    const same = local || snapshot && !supervisor && files.every(f=>sameFile(path.join(src,f),path.join(dir,f)));
    if (!same) errors.push('STALE_ENTRY:'+role);
    if (same && supervisor) {
      try {
        if (!(fs.statSync(path.join(src,'mcp-supervisor.mjs')).mtimeMs <= Date.parse(row.start)))
          errors.push('RELOAD_REQUIRED:mcp-supervisor');
      } catch { errors.push('MISSING_FILE:mcp-supervisor'); }
    }
    if (same && !supervisor) {
      for (const f of files) {
        try {
          if (!(fs.statSync(path.join(dir,f)).mtimeMs <= Date.parse(row.start)+(snapshot?1000:0)))
            errors.push('RELOAD_REQUIRED:'+role);
        } catch { errors.push('MISSING_FILE:'+role); }
      }
    }
    records.push({pid:row.pid,parent:row.parent,role,start:row.start,supervisor,local,snapshot,same,...tag});
  }
  const desktop = records.filter(r=>r.host!=='cli');
  for (const r of records) {
    const errors = r.host === 'cli' ? warnings : issues;
    if (r.host === "unresolved") continue;
    const siblings = records.filter(x=>x.host===r.host && x.root===r.root && x.role===r.role);
    if (r.supervisor) {
      if (siblings.filter(x=>!x.supervisor && x.parent===r.pid).length!==1)
        errors.push('WORKER_MISSING_OR_AMBIGUOUS:'+r.role);
    } else if (r.role !== roles[3] && !siblings.some(x=>x.supervisor && x.local && x.pid===r.parent)) {
      errors.push('UNVERIFIED_PARENT:'+r.role);
    }
  }
  for (const role of roles) {
    const candidates=desktop.filter(r=>!r.supervisor && r.role===role && r.host===family(role));
    if (candidates.length>1 && !Object.hasOwn(pins,role)) issues.push('AMBIGUOUS_DESKTOP_WORKERS:'+role);
    if (!candidates.length) issues.push('NOT_RUNNING:'+role);
    if (Object.hasOwn(pins,role) && !candidates.some(r=>r.parent===pins[role][0] && r.pid===pins[role][1]))
      issues.push('NATIVE_PID_MISMATCH:'+role);
  }
  for (const host of ['codex','antigravity']) {
    const group=desktop.filter(r=>r.host===host);
    if (new Set(group.map(r=>r.root)).size>1) issues.push('MULTIPLE_DESKTOP_HOSTS:'+host);
  }
  return records;
}
