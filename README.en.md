# Codex ↔ Antigravity Bridge Kit

> **v8.0.0** reports redirected backup paths and prevents stray Windows cache files during isolated tests. It includes [Codex registration and relay recovery](docs/recovery.md) and [Windows preflight and receipt checks](LOCAL.md).

[简体中文](README.md) · [Download the Windows release](https://github.com/wangtengteng888/codex-antigravity-bridge-kit/releases/tag/v8.0.0) · [Changelog (中文)](CHANGELOG.md) · [Upstream](https://github.com/buidangminh23/codex-mcp-bridge/tree/908740a05ba5bd68eb60591811836989a3cfbd95)

**Windows · v8.0.0 · MIT**

This independent maintenance kit updates an existing **@minhspark/codex-mcp-bridge 3.2.5** installation for bidirectional communication between Codex Desktop and Antigravity Desktop. It ships replacement modules, an installer with rollback, a runtime checker and reproducible regression tests. It is unaffiliated with OpenAI, Google and the upstream project.

Use it if a completed conversation from a deleted project blocks a reload, a CLI worker masks a missing desktop service, or a newly created thread takes time to appear. See the [illustrated overview](README.md) and [second-PC acceptance prompt in Chinese](docs/second-pc.md).

## First installation or incremental update

For the default Windows profile, sign into both desktop clients and open the same trusted local project. Ensure Codex CLI, Python 3.12, Node 24, npm and Git are available. Download the attached Windows ZIP and verify its digest and manifest as described below. Run `python -B ./setup.py plan --project "<absolute project path>"` from the extracted folder. Wait for active requests to finish. If the plan succeeds, replace `plan` with `apply` to update a registered installation. No scheduled updater runs.

For entirely absent registrations, add `--register` to enable desktop tasks and allow the upstream installer to bootstrap its executor. Only on a first installation with no policy or prior revocations, add `--allow-project` as well to authorize just that project. When the core is missing, both plan and apply stage it temporarily via the pinned npm lock with lifecycle scripts disabled. Select a single worktree root for an initial Git grant. Keep the printed local backup private. Module rollback uses its `modules` subfolder. Registration snapshots and `before.json` require separate manual review to restore only affected settings. Never overwrite later edits. A missing snapshot means the file did not exist before registration. See below for core-only maintenance.

### Find a redirected Windows backup

The default core matches RC4 and RC5. Keep the extracted v8.0.0 tools and skip writes when the registered installation reports `changed=[]`. Windows can redirect local data for Microsoft Store Python and for a regular Python installation launched from Codex Desktop. Setup and repair commands keep the original `Backup:` line. The `Recovery directory:` line identifies the local registration records. If Windows redirects local app data, they also print the physical directory for inspection in File Explorer. For undo, use the original backup path in the same desktop environment with the same Python installation. For a core update made by `setup.py`, append `modules` to the original backup path when rolling back. Keep both locations private. The original RC4 archive predates these messages.

## What changes

| Case | Behavior |
|---|---|
| An old project folder is gone | During reload, omit an in-memory observation only if a matching, durable, completed native reply proves its request, sender, account, operation, project and thread. Leave on-disk records intact. |
| A new Codex thread is absent from the recent list | Poll its original request. Never repeat the create operation because the list is late. |
| Antigravity replies before its receipt is committed | The online read waits for the sidecar's recorded result. |
| Desktop and CLI run together | Inspect process ancestry, creation times, arguments, module hashes and optional native PID pairs. Report independent CLI problems separately. |

## Before applying

Use Windows PowerShell or PowerShell 7, Node.js 24, Python 3.12 and Git for Git workspaces. The example assumes the package is installed under the current user's local application data. Adjust the installation root to the folder **containing** `node_modules`. Run the commands from an extracted release directory outside the installation tree.

Download the attached release ZIP and compare its SHA-256 with the value on the release page. The file manifest covers the release contents except itself. Verify it before running code.

```powershell
$ErrorActionPreference = 'Stop'
foreach ($line in Get-Content -LiteralPath ./SHA256SUMS) {
    if ($line -notmatch '^([0-9a-f]{64})  (.+)$') { throw 'Invalid manifest' }
    $expected = $Matches[1]
    $file = $Matches[2]
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $expected) {
        throw "Checksum mismatch in $file"
    }
}
$Install = Join-Path $env:LOCALAPPDATA 'codex-mcp-bridge'
python -B ./install.py plan --install $Install
if ($LASTEXITCODE) { throw 'Inspect the install directory and module digests' }
```

The plan accepts known 3.2.5, V7 and V8 core module sets. Stop on unrecognized local edits or mixed versions. If the plan reports no changes, skip apply and keep your earlier backup.

## Apply and verify

Wait for active calls and approvals to finish. Use a new private backup path outside the installation, release and cloud sync folders. Keep the printed path for rollback.

```powershell
$Backup = Join-Path $env:LOCALAPPDATA ('bridge-rollback-' + [guid]::NewGuid())
Write-Output $Backup
python -B ./install.py apply --install $Install --backup $Backup
if ($LASTEXITCODE) { throw 'Installation stopped' }
python -B ./install.py check --install $Install
if ($LASTEXITCODE) { throw 'Module verification failed' }
```

The base package still reports 3.2.5. A disk check alone does not confirm that a running desktop has reloaded. From your authorized project, use Codex's `antigravity_bridge_status` and `native_relay_status`, and Antigravity's `agent_bridge_status(checkReadiness=true)`. Confirm that automatic reload is current, the sender is verified, and Codex is available and can create a thread.

Set `$Project` to the absolute path of an existing authorized project. The checker uses the standard user-level Antigravity configuration path. It takes a process snapshot and checks Git identity using the caller's environment and an **estimate** of the agent's search path.

```powershell
$Project = Read-Host 'Absolute path of an authorized project'
node ./runtime.mjs $Install $Project --wait-sec=30
```

Exit code 2 requires investigation. If multiple workers serve a role, supply the supervisor and worker PIDs from **that desktop's current status**. Replace the examples below. Never pick a process solely by its name or age.

```powershell
node ./runtime.mjs $Install $Project `
  --pin=antigravity-bridge:101:102 `
  --pin=native-relay-companion:103:104 `
  --pin=antigravity-outbound-bridge:105:106
```

A worker change invalidates the old PID pair. Read native status again. The polling budget is 0–120 seconds, plus time for a system query already in progress. A timeout never cancels or resends a delivery. An unrecognized host, missing evidence or pending delivery can still block reload. Do not clear pending requests to force a pass.

## Desktop acceptance

In one authorized project, create a new Antigravity conversation from Codex and follow up on its exact ID. From that conversation, verify readiness, then create a separate Codex task and follow up on that same task ID only after it is idle. Use four distinct one-time reply strings. For each operation check `reply_received`, `completed=true`, the actual reply and its persisted receipt. Expect `native-transcript` going forward and `codex_desktop_rollout` in reverse. If an operation is accepted or delayed, query the original request ID. Do not send a second copy or use a CLI session to stand in for a desktop.

## Rollback and optional diagnostics

With no work in flight, point `$Backup` at the matching backup from this installation.

```powershell
python -B ./install.py rollback --install $Install --backup $Backup
if ($LASTEXITCODE) { throw 'Inspect the installed files and backup before proceeding' }
python -B ./install.py plan --install $Install
```

The optional `--diagnostics` flag also updates the supervisor to report anonymous in-flight counts, age and retry backoff. Use the flag consistently with plan, apply, check and rollback for that operation. It takes effect on the next safe service start. Live acceptance on RC4 and RC5 covered the default core only. Diagnostics were tested in isolation.

## Reproduce the tests

With Python 3.12, Node.js 24, npm and recent Git on PATH, run this from the repository root.

```powershell
python -B ./tests/run.py
```

This downloads pinned upstream dependencies into a temporary directory using `npm ci --ignore-scripts`. It constructs and digest-checks the historical test fixture locally. It needs no desktop login, personal backup or V7 download. The release run passed 77 Node tests, 61 Python checks, seven installer scenarios and isolated setup checks. Simulated transport tests do not establish live delivery.

The [two-PC verification summary](README.md#验证范围) distinguishes live delivery from isolated tests. PC A reused the existing core, passed RC5 preflight on four authorized projects and verified four native deliveries in one project. PC B passed RC5 read-only checks on an existing installation. Its four live deliveries and six project checks were recorded under RC4. The default bridge modules match v8.0.0 byte for byte. The v8.0.0 archive was tested in isolation. Fresh registration writes were simulated.

## License and reporting issues

See [LICENSE](LICENSE) and [NOTICE](NOTICE) for the MIT license, upstream credits and changes. Please include the kit version, OS, affected component, redacted diagnostic code and minimal reproduction in an issue. Keep credentials, private paths, configuration files, transcripts and full request IDs out of public reports.
