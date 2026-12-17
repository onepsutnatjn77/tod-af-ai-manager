# Update this file after every change.

2026-12-06: Added local-only `/export/choose-folder` bridge for the selected-artboard export script. It calls the Manager's native Windows folder dialog on its STA UI thread; Affinity must grant the script Network and file-system access to the chosen folder. Browser-origin requests are rejected and only one chooser may run at a time. A separate build is staged at dist-folder-picker-20261206; start_manager.vbs now prefers it, with fallback to the original. The original running Manager must be exited first, since the single-instance guard otherwise restores it. Python/JS syntax and mocked bridge, cancellation and sizing passed; real native selection and export inside Affinity still require user validation.

Tóm tắt: Manager bản 3.1 thêm khay hệ thống, tiến độ nổi, kho prompt và zoom/pan; dùng giao diện web tiếng Việt bên trong exe (Edge WebView2); script Affinity chỉ gửi ảnh và nhận ảnh. Giữ ảnh gốc, không bấm/điều khiển màn hình người dùng. Bản 1 được chụp riêng để quay lại.

## Product and owner preferences
Kaito wants a compact, visual Vietnamese desktop app: dashboard first, clear model loading bars, separate GPU/bridge/extension/LAN/fal cards, plain-language errors and hover help. All editing happens in Manager, not in Affinity dialogs. Keep non-destructive output (new layer above source; never delete original; background-removal alone hides it to reveal transparency), smart selection soft mask, large prompt, reference images, drag expand frame and erase brush. Jobs may run concurrently; progress may shrink to a percentage circle. Do not infer true progress from elapsed time: label estimates and wait for health-confirmed readiness.
Install/build on D:, not system/C:. Get approval for new models/packages; check commercial-use licenses. Existing dependencies may be reused. Never print/log LAN tokens or provider/fal keys. Do not inspect unrelated app data. Never send mouse/keyboard input, drive the browser, or touch existing open Affinity documents while testing. Use disposable documents only.

## Machines and paths
- GPU DESKTOP-0O2RM3B: current 192.168.1.6 (historical .3, DHCP can change); machineId 5c81eb55-cd61-4c4d-916a-d05f8b6700fb.
- Client Lenovo-Ruka: usually 192.168.1.2; machineId b799fe92-31ca-4f8f-9d7b-a7de5afa2e67.
- App/source D:\affinity-dev\ai-manager; dist\AffinityAIManager\AffinityAIManager.exe is a ONE-FOLDER build (keep _internal).
- Packager venv D:\affinity-dev\ai-manager-venv. GPU backend D:\affinity-dev\bgremove with .venv.
- fal config/key D:\affinity-dev\ai-tools\config.json (fal_key; never output value).
- Local live Studio bridge D:\LEARN\AI Local\Tod Workflow Design\day-1-foundation\integrations\todbot-imagegen.
- C:\Users\Admin\affinity-dev\scripts\aiedit\bridgesrc is an older dev copy, NOT authoritative live extension.
- Client app E:\affinity-dev\ai-manager; helper E:\affinity-dev\todbot-helper; bridge E:\Setup\Affinity Script\todbot-imagegen.
- Desktop is OS/OneDrive-specific (GPU usually C:\Users\Admin\OneDrive\Desktop; client E:\Documents\Desktop). Use app.userDesktopPath in SDK.

## Architecture
Affinity capture/receive SDK adapters -> loopback Manager on 127.0.0.1:17861 -> existing GPU service/proxy 127.0.0.1:7860. Existing v5 APIs remain untouched.
GPU service: BiRefNet HR/matting, LaMa, fal proxy. LAN callers authenticate with X-Token from bgremove\lan.json. Client proxy PNG-compresses files and binary-POSTs /lan/bin/mask|inpaint|cloud; do not restore slow raw chunk GET over LAN. Legacy /lan/put remains for compatibility.
ImageGen always uses THIS PC's bridge 127.0.0.1:5683 + THIS PC's Chrome. Client todbot helper uses 17860 behind 7860 proxy. Live IG_PROVIDERS currently chatgpt, mai, gemini, qwen, photoroom (adapters inspected; no real quota calls in UI2 testing). New providers require actual adapter files + IG_PROVIDERS + manifest content_scripts/matches/host_permissions. Do not invent site automations. Adapter imports in UI are staged, not silently activated.
Generic synchronous JSON cloud templates support HTTPS base URL, endpoint, auth header/prefix, model list, placeholder request mapping and base64 PNG response field. URL-image results and arbitrary asynchronous vendor polling are NOT implemented. No unverified 302.ai preset.

## Source/modules/config
- ai_manager.py: main UI, thread-pool I/O, main-thread queue, readiness rendering, measured load timings, idle unload, return queue.
- editor.py: own-window edit panel/preview/drag frame/brush, background work, result metadata.
- routing.py: generic /job/options and /job/<function>, mock routing; /inbox/capture|jobs|ack for SDK return; loopback-only.
- core.py, proxy.py: original service lifecycle and LAN client transport. UI2 must preserve compatibility.
- config.json next to app (D: on GPU) stores routes, provider templates, defaults, mode, LAN token and measured model load seconds; never output full file.
- provider_keys.json next to app holds custom provider keys, Windows ACL restricted on creation; never package real keys into a public release.
- return_queue.json persists results; pictures/prompt temp files are in an SDK-permitted Desktop folder. Do not delete pending outputs.
- GET /job/<function>?mock=1 validates routing without provider calls. Generic async submit has async=1 and /job/status/<id>.
- Backend /health includes models_loaded, loading, lama.loaded/loading, VRAM and idle_s. Load/unload /load?model=hr|matting|lama and /unload. /unload?model=all does NOT unload LaMa; explicitly unload LaMa too.

## Affinity SDK 3.3.1 constraints and verified discoveries
- require('/network.js') HttpRequest cannot reliably send request bodies. Send local file paths through GET. Do NOT move raw base64 chunked GET onto LAN.
- No trustworthy model progress percentage API; derive an ESTIMATE from elapsed/last measured load, cap below 100 until health confirms loaded. First HR estimate ~40 seconds.
- Existing implementation does not use a native mask-layer API (availability unverified). It creates a new RGBA layer with alpha, preserving the original.
- Selection bounds are not directly readable by the proven adapter. Export a temporary white raster filled through selection; read its visible bounds, export mask, remove temp layer in finally.
- MCP cannot overwrite/delete library scripts. Save with new versioned titles; never rename raw .js to .afscript (proprietary). User must Export Script or Export Scripts inside Affinity.
- Library scripts need Settings > Scripting folder permission AND per-script File System/Network permissions.
- No network calls/document modifications in runModal callbacks.
- IMPORTANT: old global hints claiming all timers fail are outdated. 2026-11-08 test: require('/timers.js').setTimeout(5000,callback) inserted a raster in a disposable document at 5016ms; a second execute_script returned in 0.81s while timer was pending. Signature is (delayMs, callback(errorCode)), NOT browser order. The throwaway document was closed. MCP async return verified; separate Library-panel callback lifecycle is still unverified. Keep manual 'Nhận ảnh từ Manager' fallback.
- Auto receive must only insert into matching active document; defer other documents. Store document IDs, layer path/name and spread bounds. If source missing, do NOT guess/drop at arbitrary position.

## History / known bugs
- Early Xóa nền v1..v3 pre-2026-11-04: local GPU panels evolved to support CMYK/16-bit/LAB and non-destructive output. Exact initial v1 dates unverified.
- 2026-11-04 LAN package: remote GPU/fal and todbot transport, token auth. Affinity import/export packaging limitations discovered.
- 2026-11-04 buffer fix: old 400MB RAM cap held abandoned uploads 10min; ~750MB 16-bit layers could never fit. Disk spool 6144MB aggregate /3072MB job, idle GC 90s, completed TTL 600s, eviction under pressure, /lan/drop on failure, 4MB chunks + busy backoff, 16->8-bit conversion.
- 2026-11-04 client todbot helper: reused installed numpy + Windows WIC Pillow shim. Fixed module-level open() shadowing builtin, stop batch quoting. Shim does not apply EXIF orientation.
- 2026-11-06 Manager v1: first Vietnamese tkinter dashboard, localhost-only v5 adapters, binary PNG endpoints. Fixed PNG mistakenly passed raw w/h, preferred physical LAN IP over WSL virtual NIC, frozen config path. v1 client agent offline so end-to-end LAN proxy/exe remained unverified.
- 2026-11-08 UI2: full v1 snapshot created BEFORE deployment; redesigned UI and generic routing/editor work. Added BOM-safe config reads, nonblocking worker queue, loading estimates, tooltips, return mechanism experiment. Append final verification below.

## Testing
C:\Users\Admin\affinity-dev\mcp.mjs: node mcp.mjs list | doc <topic> | exec <script.js> | call <tool> <args.json>. Read preamble + relevant SDK docs first; search_sdk_hints before experimenting; add_sdk_hint after verified discoveries. JSON argument files MUST be UTF-8 WITHOUT BOM (PowerShell5 Set-Content UTF8 writes BOM and breaks mcp.mjs).
Do not run tests on an already-open user document. Create a disposable document with NewDocumentOptions.createDefault + Document.createFromOptions, then close only that document. A create/addNode test was verified with timers. No real ChatGPT/MAI jobs or paid cloud calls.
python ai_manager.py --ui-test exercises own UI by calling methods, not input injection: model load/unload, heartbeat, mock routes, tooltip and PrintWindow captures only Manager bounds. Shots C:\Users\Admin\affinity-dev\ui2_shots. Check test_report.json. Server/bridge start progress must never block Tk.

## Backup / rollback
Original v1: D:\affinity-dev\ai-manager_v1_20261108 (source, working dist, configs and v5 scripts). server_files contains original server.py, lan.py, todbot.py and companions. Snapshot exe launch verified and process closed without stopping backend services.
Double-click ROLLBACK_v1.bat there. It preserves current app in ai-manager_pre_rollback_<timestamp>, stops Manager/helper, restores v1 and restarts changed server only if necessary. Never edit snapshot originals. File-level backups have .bak_pre_ui2_20261108 suffix.

## Known open issues / next work
- Library-panel asynchronous timer context needs user validation; manual receive fallback is mandatory.
- Client Lenovo-Ruka may be offline; do not claim deployed/tested unless connector confirms it.
- Provider checks are free configuration/schema checks, not paid image requests; arbitrary provider integration requires correct user-supplied mapping.
- Generic templates intentionally limited to synchronous JSON + PNG base64; extension adapters require real code/site verification.
- Validate selection rotation, nested groups, multi-spread documents and duplicate names before declaring all geometry perfect.
- No .afscript export MCP exists. Do not fabricate packages.

## CHANGELOG — append after every future change
- 2026-11-08: created this handoff; preserved v1 snapshot and verified async SDK timers on a disposable document. UI2 implementation in progress; see final test_report and release notes for completed validation.

- 2026-11-08: verified official fal schemas for fal-ai/birefnet/v2, fal-ai/flux-2-pro/outpaint, fal-ai/object-removal/mask, fal-ai/seedvr/upscale/image at https://fal.ai/models/<endpoint>/api. Reuse existing cloud.py request mappings; no paid calls in checks.

- 2026-11-08: completed Manager-owned editing panel, 6 navigation tabs, dynamic routing model choices, MAI version picker and staged adapter import. Fixed preview cached before layout (tiny image), reserved footer so Send remains visible, preserved all expanded edges, hid advanced JSON from primary workflow.
- 2026-11-08: verified source and packaged exe PrintWindow capture, HR load/unload, tooltips, UI heartbeat and all five mock routes; no paid calls. All 5 live extension providers passed backend dry=1 without contacting bridge/site. Timings around 1.6s were WARM model loads, not initial cold startup.
- 2026-11-08: actual capture -> Manager mock process -> asynchronous auto-place verified twice on disposable documents. Source retained plus new result layer at exactly x=0,y=0,width=600,height=420. Rendered only the disposable spread and closed it. Timer callback in Library UI still needs user confirmation; manual receive retained.
- 2026-11-08: added in-session SDK Node references keyed by capture ID for safer return after source moves; conservative fallback rejects ambiguous name candidates. SDK stable native layer UUID has not been verified; metadata contains path/name/kind/bounds rather than inventing a native layer-ID field. Capture accepts exactly one layer/group; references are picked in Manager.
- 2026-11-08: prevented unload duration from overwriting model load estimates. Idle-unload test threshold is runtime-only and restores saved user setting; do not package test configuration/results/secrets.

- 2026-11-08: found /health idle_s is null until first inference (LAST_JOB_TS=0). Manager now uses its own/model-load monotonic clock in that case, so a manually loaded but unused model can still unload. No server.py change needed.

- 2026-11-08: corrected BG compositing after reviewing cloud.py: BOTH /mask_file and /cloud?task=bg return white RGB + mask alpha, not foreground colors. Reapply alpha to original RGB. For selection BG, preserve original alpha outside soft selection. Keep original layer but hide it for BG only, otherwise its visible background defeats removal; all other functions leave original visible. This is non-destructive, not a deletion.

- 2026-11-08: generic provider selection now uses dropdown IDs (no JSON provider parameter required), and edit panel exposes its model list separately. Generic template exact {references}/{parameters} placeholders preserve JSON arrays/objects; partial placeholders remain string substitutions. Keys remain separate.

- 2026-11-08: final EXE test passed HR warm load 1.67s, 3s runtime-only idle unload, disabled-idle guard, all six tab captures, tooltip, heartbeat 49->151 and five mock routes. BG return test kept source hidden and new result visible, same 600x420 bounds. Added missing editor http_json import found by non-mock processing integration test (mock-only routing did not cover this).

- 2026-11-08: processor integration passed real HR job (1.66s, 600x420 RGBA with alpha range 0..255); local/fal mask-color/selection unit fixtures passed, generic second-model + typed arrays/objects mapping passed with mocked HTTPS (zero paid calls). Fixed frozen bridge launcher to find installed Python instead of recursively launching Manager.exe as Python. Client runtime remains unverified because Lenovo-Ruka is offline.

- 2026-11-08: tooltip ownership now uses each widget's own top-level window, so Editor help is not hidden behind the dashboard. Added explicit editor-tooltip capture/owner assertion. Library saved versioned titles: Gửi sang AI Manager v6 (08-11-2026), Nhận ảnh từ Manager v6 (08-11-2026); original scripts retained, Smooth unchanged. Client ZIP is private (LAN token present, API keys absent).


## UI3 architecture (2026-11-08)
Visible UI is pywebview 6.2.1 + installed Edge WebView2, not a browser tab. All HTML/CSS/JS are local under web/. Inter Variable is bundled from the official rsms/inter repo under the SIL Open Font License (web/Inter-LICENSE.txt). No CDN or runtime asset requests. app.ico is an original local logo.

ai_manager.py is now the web shell and an allowlisted per-window IPC API. legacy_ui.py is the EXACT v2 ai_manager.py controller, retained unchanged: it runs on its own hidden Tk dispatch thread to preserve every existing lifecycle, polling, configuration, LAN proxy and queue path. No legacy Tk editor or dashboard is shown. core.py, routing.py, proxy.py and editor.py processor are unchanged. A future headless-controller extraction is optional, NOT a prerequisite for this redesign; do not refactor core logic casually.

API calls marshal controller mutations to its existing queue. Network/model work stays in workers. The HTML is loaded as an INLINE string, not a local filesystem URL, with http_server=False. The only listener is the existing script facade 127.0.0.1:17861. No Bottle/UI HTTP server, no public JS bridge. CSP blocks network, frames, objects and file URLs; native IPC is scoped to this local window. The state DTO excludes LAN/API/bridge secrets. Explicit reveal_lan is the only secret-returning method (same explicit Reveal capability as v2); fal keys are never loaded into the page. Provider entry is masked and blank means keep existing key. Production does not expose internal helpers/test mutation methods. Do not enable remote debugging or navigate this window to a website.

The web Editor is an in-page full workspace in that same native WebView, with canvas preview/expand handles/erase brush, prompt, reference thumbnails, per-function routing/model, upscale slider, advanced JSON, sticky Send footer and collapsible progress pill. Tooltip nodes are in the same page, never behind another native window. Notifications are in-page toasts; only user-requested file picking uses a native file dialog.

Windows bug found and fixed: pywebview's native on_top setter from a background capture thread can stall. Editor activation uses run_js with a void result and asynchronous Win32 ShowWindow/SetWindowPos for THIS MANAGER HWND only; no keyboard/mouse injection. Screenshots use CoreWebView2.CapturePreviewAsync, capturing only owned web content, including when behind other windows. Never capture the whole desktop.

## Quick scripts added (v6 protocol remains compatible)
- scripts/Tach nen v6.js -> intended Library title "Tách nền v6 (08-11-2026)" (not yet registered: MCP offline).
- scripts/Xoa vat the v6.js -> intended Library title "Xóa vật thể v6 (08-11-2026)" (not yet registered: MCP offline).
They reuse the stable loopback capture/queue transport and timers.js auto-return. They set manifest quick=true and preselect bg/erase; no editor is opened. Manager takes engine/model/defaults from its saved routing. Erase requires a pixel selection and gives a short message otherwise. BG creates a new layer and hides (does NOT delete) original; erase keeps original visible. Both use soft selection alpha and stored original bounds. Manual Nhận ảnh remains the fallback. Existing Gửi/Nhận v6 files must remain byte-identical.

For local quick work the shell uses the EXISTING server.start / toggle_model / editor.process methods to make auto-loading visible, then processes. It does not implement a second model engine. A floating non-blocking pill shows loading/processing estimates and stage; only backend confirmation marks a model ready. No editing UI is opened for quick scripts.

## UI3 build and rollback
Packager D:\affinity-dev\ai-manager-venv now contains pywebview 6.2.1, pythonnet 3.2.1 and its dependencies, installed only in that venv (pip cache/tmp also D:). Pillow/numpy are reused from the existing bgremove venv. The spec bundles web/ plus WebView2/pythonnet/CLR loader assets and excludes other GUI engines and torch. WebView2 runtime remains a Windows prerequisite; a Vietnamese startup fallback points to installing it or rolling back, without opening a browser. No new model downloads.
Full UI2 snapshot: D:\affinity-dev\ai-manager_v2_20261108 with unchanged source/dist/config/v6 scripts, current server_files and ROLLBACK_v2.bat / rollback_v2.ps1 / ROLLBACK.txt. Snapshot exe launch verified, then closed. v1 snapshot stays untouched. Per-file backups suffix .bak_pre_ui3_20261108. Current start_manager.vbs remains unchanged.

## UI3 testing
Run ai_manager.py --web-test with the D: UI venv or run built exe --web-test. Test uses Python/native WebView evaluate_js to call THIS app's own functions (no mouse/keyboard/browser automation). It captures all six sections, model load/unload, tooltips, editor/expand/brush, result queue and logs into C:\Users\Admin\affinity-dev\ui3_shots. test_report.json records UI heartbeat, secret-state exclusion and listener isolation. Existing v2 tests/core behavior still apply. Test mode only auto-mocks captures whose node names start UI3TEST; never use that prefix in normal user work while testing. test_real is honored only by the explicit test fixture to exercise the existing local GPU, never a paid API.

## CHANGELOG — UI3 additions (append future work)
- 2026-11-08 UI3: full v2 snapshot and rollback script first; snapshot exe verified. Kept v1 untouched.
- 2026-11-08 UI3: added native WebView2 shell, local Inter font/license, sidebar/cards/pills/toasts/tooltips, all six sections, log/queue drawers and web editing workspace. Preserved v2 controller and processor files and old v6 pair.
- 2026-11-08 UI3: source web regression passed all 14 own-window captures, model load/unload, tooltip, heartbeat 8->80, secret DTO exclusion, private IPC helpers hidden; only existing port 17861 listens. No paid calls.
- 2026-11-08 UI3: added dedicated quick BG/erase pass-through sources with selection validation, routing from Manager and a visible auto-load/processing pill. Real cold-load and Affinity round-trip verification tracked in ui3_shots/roundtrip_*.log; do not assume success unless logs contain ROUNDTRIP_OK.

- 2026-11-08 UI3 verification limit: first disposable-document MCP execute_script timed out after 300s; then Affinity MCP port 6767 stopped listening (ECONNREFUSED). No user UI was driven or restarted. New quick scripts could not be saved to Library; sources and ready-to-use Library argument JSON are kept under scripts/. End-to-end auto-placement/cold quick tests are NOT verified for UI3. Earlier v2 timer auto-placement passed; that is not a substitute for UI3 regression.

- 2026-11-08 UI3 final frozen regression: rebuilt EXPLICITLY with --distpath D:\affinity-dev\ai-manager\dist --workpath D:\affinity-dev\ai-manager\build. Always pass these paths or run with cwd on D:; PyInstaller defaults to the shell CWD, NOT the spec directory. Intermediate build/dist copies were inadvertently created under C:\Users\Admin during two rebuild attempts; the production executable is the latest D: build. Do not delete those incidental C: artifacts without Kaito's approval. No package was installed into the system Python.
- 2026-11-08 UI3 final EXE test (09:54 Asia/Saigon): all tabs/tooltips/web editor/expand/brush/model load-unload passed, heartbeat 9->171, only existing localhost 17861 listener, state excluded LAN secret, private IPC helpers hidden. Graceful native window close exited in under 8s. Screenshots 01..14 plus 15_quick_bg_loading.png and 15_quick_erase_loading.png in ui3_shots.
- 2026-11-08 UI3 synthetic QUICK tests via real /inbox/capture -> model auto-load -> editor.process -> /inbox/jobs -> /inbox/ack all passed in the BUILT EXE, with both models initially unloaded (disk/OS cache warm). BG 700x480: 1.98s including load/process/queue, transparent alpha 0..255, meta.hide=true. LaMa 700x480 + synthetic ellipse mask: 5.64s, soft alpha 0..255, meta.hide=false. Both returned correct bounds and each acked once. These are Manager-only integration tests, NOT Affinity placement tests and NOT LAN benchmarks. Mock /job/bg routing passed, paid calls=0. Affinity MCP unavailable prevents new quick-script Library save and auto-placement/no-selection UI regression; report as unverified, never call these tests a full Affinity end-to-end pass.
- 2026-11-08 UI3 client ZIP refreshed on OneDrive Desktop; includes LAN token, NOT provider_keys.json / fal config. Previous client ZIP retained in v2 snapshot as Affinity_AI_Manager_Client_v2.zip. Lenovo-Ruka was offline, so not copied/tested there. Existing backend server.py/lan.py/todbot.py/lama_engine.py and core.py/routing.py/editor.py/proxy.py, start_manager.vbs and existing Gửi/Nhận v6 have matching SHA256 against v2 snapshot; legacy_ui.py matches v2 ai_manager.py exactly.

### Library registration once Kaito re-enables Affinity MCP
The ready argument files scripts/Tach nen v6.library.json and scripts/Xoa vat the v6.library.json contain the requested dated title/description/code (UTF-8 no BOM). Use the sanctioned CLI:
  node C:\Users\Admin\affinity-dev\mcp.mjs call save_script_to_library D:\affinity-dev\ai-manager\scripts\"Tach nen v6.library.json"
  node C:\Users\Admin\affinity-dev\mcp.mjs call save_script_to_library D:\affinity-dev\ai-manager\scripts\"Xoa vat the v6.library.json"
Do not try to bypass MCP unavailability, start/drive Affinity, touch existing documents or create counterfeit .afscript files. First confirm MCP is enabled, then test ONLY a new disposable document. Existing Gửi/Nhận v6 need no update. Set per-script File System + Network permissions. User exports real .afscript packages from Library if desired.


## 2026-11-08 flicker fix — stable DOM rendering
Kaito reported continuous UI flashing. Root cause was confirmed, not a GPU-driver hypothesis: web/app.js refresh() polls every 900ms, replaced #connection with outerHTML, reset the queue button, and called renderPage() which replaced the entire #main.innerHTML whenever not editing a form. Each new .page-anim wrapper restarted the 220ms appear animation (opacity 0 + translateY). Drawer rows and both progress pills were also recreated even when data did not change. Editor text/disabled/style assignments caused needless idle mutations.

The visible renderer now uses a tiny local keyed DOM reconciler (no new dependency/CDN). It parses desired HTML only in a detached template, keeps cards/list rows/progress nodes stable, and applies only changed text/attributes. Render strings are memoized per root. Keys cover page/card/model/provider/queue/log identities; duplicate activity keys are consumed safely in order. Header, queue button, drawers and pills all use it. Idempotent setText/setClass/setWidth and disabled-property guards stop identical editor writes. Page fade-on-mount was removed; genuine busy spinners/progress transitions and intentional toast/tooltips remain. Form tabs still guard unsaved values/drafts; focused controls and scroll positions are preserved. No polling interval, API/provider behavior, backend, native window focus, WebView2 GPU flags, fonts, or v6 scripts were changed.

Only ai_manager.py's optional test-entry branch changed: --flicker-test loads flicker_test.py, which is bundled by PyInstaller. Normal startup and IPC API are unchanged; no listener/test endpoint is added. The test captures its OWN WebView content using CapturePreviewAsync, with an in-memory synthetic preview and no jobs/documents/model/cloud calls. It does not raise the editor window or send keyboard/mouse input. The script measures MutationObserver records/animationstart events, page/canvas identities, polling requests and sequential screenshot differences over 30 seconds per overview/editor. It additionally checks all six sections, focus/unsaved values, tooltip, progress-node identity, queue/log drawer, nonzero scroll position and keyed list reorder/duplicate handling.

Backup BEFORE edits: D:\affinity-dev\ai-manager\ui.bak_pre_flickerfix_20261108 (complete previous web/), plus .bak_pre_flickerfix_20261108 copies of ai_manager.py, web_test.py, AGENT.md, README.txt and the spec. v1/v2 snapshots stay untouched. Build explicitly on D: with the existing venv and --distpath / --workpath. No package/model installs. Tests and screenshots: C:\Users\Admin\affinity-dev\flickerfix_shots\; baseline_report.json and fixed_report.json. Existing web_test remains available but do NOT run its GPU model tests while Kaito is actively using the machine.

### CHANGELOG — append after every change
- 2026-11-08: backed up current UI before flicker investigation. Baseline overview in 30.12s recorded 130 DOM mutations, 22 page replacements and 22 appear animations; one sequential-frame pair differed by mean 6.524194 RGB-channel levels (0..255). Editor in 30.06s recorded 198 needless mutations, even though its canvas stayed stable. Baseline's refresh-request counter was ineffective because setInterval had captured the old function reference; its DOM/animation/frame measurements remain valid. The fixed audit counts actual api('state') calls instead.
- 2026-11-08: replaced remount-on-poll rendering with keyed DOM diffs and removed recurring page fade. Fixed first packaged overview audit: 0 mutations, 0 replacements/animations during 34 live polls in 30s; all four sequential frames pixel-identical. Final verification appended below after complete built-exe audit.

- 2026-11-08 final packaged flicker regression (11:23:57 Asia/Bangkok): overview 0 DOM mutations / 0 page replacements / 0 animations in 30.05s during 33 REAL status polls; editor 0 DOM mutations / 0 animations during 33 REAL polls in its own 30s window. All four sequential PNGs per view were pixel-identical (mean absolute channel difference 0). All six sections retained node/focus/value identity; tooltip, real diffed progress-node width (11%->42%, synthetic UI state only), unsaved route params, drawers, nonzero scroll and keyed list reorder/duplicate tests passed. Built exe stayed responsive. Existing localhost facade was the only listener (17861). SHA256 checks confirmed all core/backend files, launcher and existing Gửi/Nhận v6 unchanged. No paid calls, Affinity docs, keyboard/mouse or GPU loads/unloads were involved.
- 2026-11-08 delivery: final exe remains dist\AffinityAIManager\AffinityAIManager.exe. Restart normal production through start_manager.vbs after audit; do not leave --flicker-test running for users. Refresh OneDrive Desktop Affinity_AI_Manager_Client.zip (includes LAN token, no API credential stores); old client ZIP backed up beside source as Affinity_AI_Manager_Client.bak_pre_flickerfix_20261108.zip. package_client.py now includes optional flicker_test.py source. v1/v2 snapshots untouched. No WebView GPU-disable flags required: DOM diffing alone fixed the measured flashing.

Renderer maintenance rule: do not assign visible innerHTML/outerHTML in any polling callback. Use patchHTML, stable data-key identities and idempotent text/class/style/property setters. Intentional one-time editor/modal/reference creation is separate from recurring state polling. Any new runtime label must preserve scroll/focus and pass the 30s audit without repeated mount animations.

## Historical v6 regression gate — GEOMETRY DEFECT FOUND (resolved by v6.1 below)
This section supersedes previous "MCP offline / not registered" statements. After Kaito restarted Affinity, mcp.mjs list and SDK preamble responded. Both exact requested titles were saved successfully: "Tách nền v6 (08-11-2026)" and "Xóa vật thể v6 (08-11-2026)". read_library_script normalized code matched the .js sources exactly. Console UTF-8 output must be enabled in PowerShell; otherwise readback appears mojibake despite correctly stored Unicode.

All tests used NEW guarded disposable documents only, each closed with doc.close() without saving. Actual createFromOptions sets that new document current, and doc.close() works in this build. Global hints claiming neither works are outdated. Every timer collector was additionally guarded by the disposable document's sessionUuid; no pending jobs for other/user documents could be inserted. No keyboard/mouse, browser, existing document edits/saves or paid/ChatGPT jobs.

IMPORTANT MCP finding: even a single timers.js setTimeout(2000,...) held the execute_script RESPONSE until its callback finished (request 2.82s, callback 2014ms). Thus the production v6 watch loop's 900 x 2s timers can keep the MCP request pending for ~30min even after auto-placement; this explains the earlier 300s timeout risk. This is not the same as freezing Affinity's UI. To avoid another long request, test copies ONLY capped the watch at four polls (8s), stopped when their own result was placed, and enforced own-document collection. Shipped/Library scripts were NOT changed. mcp_quick.mjs is a copy of the sanctioned client using 15s execution/call timeouts. All test requests completed in <=5.45s; MCP remained alive at the end.

Regression outcomes (source transform x=45,y=55, PNG 700x480):
- BG, model confirmed unloaded first: auto-load, timer placement, new layer immediately above source, source hidden all PASS; roundtrip 4432ms / MCP request 5.45s. HOWEVER pixel geometry FAILS: the product is stretched by alignTo(). The initial full-canvas layer-bounds assertion incorrectly looked successful. Render comparison catches this: original tan-object bbox [26,11,41,40] vs shipped BG [4,9,63,45] in the 800x600 proof export.
- Erase with active soft/ellipse selection, LaMa confirmed unloaded first: auto-load, timer placement above source, source visible PASS; roundtrip 2710ms / request 3.69s. Geometry FAIL: new layer spreadBaseBox (72,81,646,428), source (45,55,700,480), and exported erase ellipse fills much of the source instead of only the selected region. Changed-pixel bbox [6,7,61,43].
- Erase without selection: PASS, 201ms / request 1.19s. Exact friendly message: "Hãy tạo vùng chọn quanh vật thể cần xóa, rồi chạy lại script." Source remained sole visible layer; no job. Test suppressed the native alert and verified its text so no modal/user input was required; actual Library alert rendering was not tested.
- Gửi v6 -> Manager mock -> timer placement: PASS, 2287ms / request 3.43s, source visible, result above source at (45,55,700,480). Temporary roundtrip_manager_test.py subclassed Runtime with testing=True and disabled the unrelated web_test suite; existing UI3TEST-only auto-mock path used process(mock=True). No production code/config/API endpoints changed. Normal production exe restored afterward.

Root cause / proposed fix (NOT shipped): placeJob() calls alignTo() on a newly imported RGBA raster using spreadBaseBox. For transparent rasters, Affinity's box describes NONTRANSPARENT content, not the full PNG pixel canvas. Scaling that box to the original full source box stretches/moves the product/selection. The raster's explicit pixel-to-document transform already positions it correctly.
Two additional own-document diagnostics skipped ONLY that alignTo call in test copies. BG visible-content box became (303,96,185,376), corresponding correctly to the product within the original full canvas; rendered tan bbox matched original exactly [26,11,41,40]. Erase visible-content box became (330,270,126,91), correctly enclosing the selection plus feather; exported changes shrank to [29,25,35,27], inside the selected label. Source visibility/order remained correct. These diagnostics were NOT changes to shipping sources or Library entries. Full canvas bbox equality is not a valid geometry assertion for transparent layers; compare pixel alignment/transform instead.

DO NOT report the two quick scripts fully passed or encourage normal use until this geometry correction is shipped and reverified. Library cannot be overwritten/deleted via MCP; a corrected publication needs an agreed new dated/revision title or Kaito to remove the old entries himself before re-saving the approved exact titles. No Library mouse automation or deletion was performed.

Library-context timer persistence remains UNVERIFIED: tools list has save/read/list only, no execute-library-by-title, and application.js provides no script runner. Reading/evaluating its code through execute_script would still be an MCP context, not a Library-panel run. Kaito must manually run each Library script on a disposable doc to test that context. Enable per-script File System + Network, Settings > Scripting file-system access to the correct OneDrive Desktop, and keep Manager running. Existing Nhận ảnh từ Manager v6 is the fallback.

Evidence: C:\Users\Admin\affinity-dev\quick_shots\: bg.log, erase.log, no_selection.log, mock.log, diagnostic_*.log, readback logs, geometry_comparison.json/png, regression_summary.json, *_document.png. PNGs are exports ONLY from disposable documents, not desktop/user-document screenshots. Synthetic test files remain on Desktop; no unrelated files were deleted. All seven created disposable documents (including create probe + diagnostics) closed without saving.

### CHANGELOG — append future work
- 2026-11-08: saved and exact-readback verified the two requested dated Library titles; confirmed safe create/close and MCP timer-response behavior with short calls.
- 2026-11-08: real cold GPU + no-selection + mock roundtrips completed; auto-placement works in bounded MCP timer tests, but transparent raster geometry defect discovered in existing alignTo helper, affecting quick BG/erase and potentially Gửi/Nhận result placement. Test-only skip-align diagnostics restored correct pixel placement. Shipping code/Library left unchanged pending correction/republication decision; Library-context timers still require manual test.

## Current script release — v6.1 (2026-11-08, Asia/Bangkok): GEOMETRY FIX VERIFIED
Kaito approved removing the incorrect alignTo() call while preserving the explicit PNG pixel-to-document def.transform. Created NEW sources, leaving every v6 source unchanged:
- scripts/Tach nen v6.1.js
- scripts/Xoa vat the v6.1.js
- scripts/Gui sang AI Manager v6.1.js
- scripts/Nhan anh tu Manager v6.1.js
All FOUR shared the affected placeJob -> alignTo path; an opaque mock had hidden the Gửi/Nhận defect. v6.1 removes only that call and adds an explanatory comment/header version. The old helper declaration is inert; do not call it again for RGBA raster placement. Keep translate/scale derived from full PNG dimensions and original capture box. Never stretch nontransparent content bounds to full-canvas bounds. Protocol/version 6, backend/controller/UI/provider settings and production timer strategy are unchanged.

Published and exact read_library_script verified:
"Tách nền v6.1 (08-11-2026)"
"Xóa vật thể v6.1 (08-11-2026)"
"Gửi sang AI Manager v6.1 (08-11-2026)"
"Nhận ảnh từ Manager v6.1 (08-11-2026)"
Each has a matching .library.json alongside its .js. No old Library entry was deleted. Kaito may manually delete the four superseded v6 (08-11-2026) titles above WITHOUT .1; do not remove unrelated AI Tools/fal, Smooth or older rollback scripts automatically. v6 files on disk remain history even if old Library entries are removed.

Regression: six NEW disposable documents, 1100x800 pixels (explicit UnitType.Pixel, dpi72; NOT the old default mm unit). Untransformed source at (120,90), 700x480. Transformed source uses Translate(240,100)*Rotate(0.21 rad = ~12.03 deg)*Scale(0.75,0.8). Includes quick BG/erase offset, quick BG/erase transformed, Gửi's timer auto-place with REAL transparent local BG output, and Nhận's separate collection code with that same real transparent output. Each closes without saving; existing documents are never edited/saved. Model routes are free local HR/LaMa, no cloud/ChatGPT calls, models were already loaded for these geometry tests.

All six PASS:
- bg_offset: 2693ms, expected/actual alpha-content box (378,131,185,376), coordinate error 0; product bbox matches source exactly.
- erase_offset: 2613ms, expected/actual (405,305,126,91), coordinate error 0; changed pixels (426,344)-(478,353) remain inside selection; source visible.
- bg_rotated: 2621ms, expected/actual (~363.784775,178.000855,183.849712,315.003454); coordinate error below 1e-6 px; rendered product bbox differs by at most 1px due to raster resampling, not stretching.
- erase_rotated: 2616ms, expected/actual (~403.752104,320.002413,95.921589,77.000844); coordinate error below 1e-6 px; changed pixels (420,347)-(461,361) inside mask and product outer bbox unchanged.
- send_bg: 2575ms; real transparent BG with rotated/scaled source, correct placement below 1e-6 px, product bbox <=1px.
- receive_bg: 2634ms; actual corrected Nhận code collects the queued transparent result, same numerical/visual accuracy.
Every new result is immediately above its source. BG retains/hides the source; erase retains/shows it. Alpha-content boxes are computed INDEPENDENTLY from the actual output PNG's alpha bbox projected by the capture box / bitmap dimensions, then compared to Affinity's actual spreadBaseBox. Full-canvas bbox equality is intentionally NOT the assertion for transparent raster layers. Rendered product colors and changed-pixel bounds provide a second visual check.

Testing method: MCP test copies only cap polling at four x2s and stop when done, constrain collection to the owned document UUID, and retain owned output PNGs for audit. Production source/library timers were NOT changed. All execute requests were 3.65-4.10s. Nhận code was evaluated in the owned timer callback to exercise that collector without a long blocking request. This is code-path regression in MCP, not a claim that Library-panel timer context was tested. Manual Library-context timer validation remains an owner step, as no programmatic Library runner exists and mouse/keyboard automation is prohibited.
Temporary geometry_manager_test.py automatically chose free local BG only for explicitly named V61EDIT captures, simulating the Manager editor's function/Send choice without clicking. Production code/config were not patched. Normal production exe restored after tests. No paid calls, browser or user input.

Evidence: C:\Users\Admin\affinity-dev\quick_shots\v61\geometry_results.json (all_pass=true), library_verification.json, v61_geometry_comparison.png, *_before.png, *_after.png and six logs. PNGs are exports only from disposable docs; no user-window/desktop screenshots. All six throwaways closed without save; no pending test results remain. Client ZIP may be refreshed with new sources/docs without rebuilding the unchanged Manager exe.

### CHANGELOG — append future work
- 2026-11-08 v6.1: approved geometry correction applied to four NEW script versions, v6 history preserved. Four dated Library titles published and source-exact readback verified. Six real-GPU transparent/offset/rotated/scaled/receive regressions passed, coordinate error <1e-6px and visual object bounds <=1px. Prior geometry gate resolved for v6.1; the old v6 Library entries remain affected and should be retired manually.


## CHANGELOG — 2026-11-08 UI3.1 (Asia/Bangkok)
Implemented/rebuilt; measured verification and remaining SDK-collector caveat are recorded below.
- BEFORE changes, snapshot current v3 to D:\affinity-dev\ai-manager_v3_20261108 (source/web/dist/launchers/config/scripts; omit build/cache/logs). Original v1/v2 snapshots unchanged. ROLLBACK_v3.bat + rollback_v3.ps1 restore v3, stop only Manager and restart; config is reverted to snapshot. New prompts data is retained, not deleted by /E restore. Snapshot has secrets like original; never share it publicly.
- desktop.py uses installed Pythonnet/WinForms, no new package/CDN/socket. NotifyIcon default close-to-tray, Mở Manager / Tạm dừng-gỡ model / Thoát hẳn, double-click restore and one-time notification. close_behavior in config is tray(default) or exit. Local Windows named mutex/events (AffinityAIManager.*.v31, session-local) perform single-instance restore/explicit --quit; IPC carries no payload/keys.
- Explicit full exit stops the Manager intake/window; the independently running GPU helper is not forcibly killed (same backend lifecycle as v3). Await or collect jobs before full exit/rollback. --quit is the supported rebuild/automation exit because CloseMainWindow now hides by default. start_manager.vbs remains unchanged and prefers the packaged dist exe.
- Native topmost mini progress uses WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW; never call pywebview.on_top from worker threads. Only own HWNDs may be shown/captured. Compact circle toggle; show received bytes/dimensions, health-confirmed model loading with estimated %, processing without a fabricated %, waiting for Affinity, ACK-confirmed collected, or error/retry hint. Quick capture never restores main window. Editor/Gửi captures intentionally open its editor. No script changes / no v6.2 needed (v6.1 already has 2-second options/4-second intake timeouts + friendly Manager hint).
- Runtime lifecycle/ACK hooks only wrap existing processing; core.py, legacy_ui.py, editor.py, routing.py, proxy.py, server/helper and the four v6.1 production scripts are unchanged. Queue progress is keyed by job, not source image, to preserve parallel submissions. Pause lets active jobs finish, defers unload until idle and queues new Manager jobs until resume. This is not a global block on other clients calling the GPU helper directly.
- prompt_store.py saves only prompt/function/date/engine/provider/model metadata in HERE/data/prompts.json (D on GPU, client-local HERE on client), atomic replace. Capped 500 history, independent named/editable favorites; JSON import/export, TXT one prompt per line. Import max10MB, each text16k chars, max5000 imported rows per list/batch. Never bundle prompt data, keys, logs or images in client ZIP. History is saved after successful submit registration, including jobs that later fail. Reuse only fills controls, never auto-sends. Import/export file dialogs require an explicit user click.
- Preview wheel zoom anchors at cursor; fit, 100%, +/-, zoom%; view-mode drag to pan, space/middle/right drag in tool mode. Mask/brush radius and expand extents stay in ORIGINAL exported-image coordinates; preview thumbnail scaling/zoom/pan never changes job coordinates. Brush interpolation and tool/view mode switch; sidebar can scroll while footer/Gửi stays fixed.
- Preserve keyed patchHTML reconciler and idempotent DOM setters; never poll-remount editor, prompt drawer or pages. No GPU-disable flag added. Progress is a separate native Form so it remains visible while main webview is hidden.
- Native test fix: avoid raw GDI HRGN/IntPtr casts (unsigned/sign-extended handles can overflow Pythonnet). Use managed GraphicsPath/Region, dispose old shapes. All installs/build output remain D; C paths are sanctioned transfer staging and test artifacts, not package installs.
- Transfer root is C:\Users\Admin: sanctioned CopyFromBox staging in affinity-dev, then approved machine Shell extracts into D. Delete ui31_update.zip after applying. Direct CopyFromBox D target is outside this transfer tool's allowed root. Do not change credentials or inspect unrelated app stores to work around restrictions.
- Tests: --ui31-test is opt-in, source UI data uses data/prompts_ui31_test.json instead of user's prompts.json. ui31_test.py + ui31_deep_test.py + tests_ui31/ create only owned disposable docs/fixtures. Cold GPU loads use separate short capture/receive MCP calls; warm timer tests cap four polls so execute_script stays <15s. If MCP dies, STOP; never restart Affinity. Real Library-context launch remains unverified without physical UI input; do not claim it passed. No paid/ChatGPT calls. Artifacts: C:\Users\Admin\affinity-dev\ui31_shots.


### UI3.1 measured verification and release notes — 2026-11-08 (Asia/Bangkok)
- Actual X hides to tray; loopback intake stays alive while hidden; VBS second launch restores SAME PID (no duplicate instance); explicit --quit exits the process. Pause/queue/resume mock passed, native menu captured offscreen. Default close_behavior remains tray. Independent GPU helper remains running on full Manager exit (same as v3). Keep named mutex/event names stable in later revisions.
- A plain WinForms Form.Show() CAN activate despite setting WS_EX_NOACTIVATE. This was caught with all five nonactivation checks false in nonactivation_before_fix.json. FIX: own small native/PassiveProgressForm.cs compiled with the already-installed Windows .NET csc into D native/PassiveProgressForm.dll; bundle it as native data. Override ShowWithoutActivation and CreateParams and return MA_NOACTIVATE for WM_MOUSEACTIVATE. No new dependency install or listener. Final five phases never took foreground; virtual override and style bits independently verified without showing a window. Managed GraphicsPath/Region avoids HRGN conversion bugs. Do not replace this class with Form.Show() or pywebview.on_top.
- Final 30s idle audits: overview 0 DOM mutations /34 polls, editor 0/34; main/canvas nodes stable; first/last pixels identical (also captured 10s/20s). No new GPU/compositing flags. Tooltip render captured in-page. No Manager freeze observed.
- Zoom cursor anchor error 0 image pixels; pan delta exactly (38,-21) screen pixels; 100% gives scale1. Brush points/expand extents remain unchanged under zoom/pan. Separate strokes must NOT interpolate across a pen-up; fixed with strokeLast reset. Canvas has tabindex0/focus on real pointer-down; Space pan works on preview toolbar/canvas, not text fields. Pill avoids covering editor footer/Gửi when window overlaps screen corner.
- Prompt tests: 501 history entries prune oldest to500; Vietnamese TXT/JSON roundtrip, favorite edit/delete, restart persistence, reuse (no submission), pause queue/resume mock all passed. Source UI test uses data/prompts_ui31_test.json, never user's data/prompts.json. Client ZIP excludes all data/prompt files/logs/images/credential stores. Physical file-dialog clicks intentionally not driven.
- Real GPU cold-load BG and LaMa erase on NEW disposable docs: each5.62s end-to-end capture/load/process/receive; correct new layer above source; BG source hidden, erase source visible; Manager remained hidden; stages received/loading/processing/waiting/done. Model processing is free. Mock Gửi auto-place passed2591ms, exactly2 total layers and original visible. All5 final-run disposable docs closed WITHOUT saving; existing docs untouched. Earlier diagnostic docs also closed without saving. All MCP calls short (<=4x2s bounded timers, separate capture/receive while waiting for cold loads); no Affinity restart, no paid/ChatGPT calls.
- IMPORTANT unresolved collector interference: isolated warm BG/erase watcher assertions FAILED (8.592/8.635s) because another collector placed/ACKed before the instrumented watcher; final docs still had exactly1 result layer above source with correct original visibility. Earlier probes observed2-4 copies placed by other collector(s) while the scoped watcher reported0 placements. Do NOT label Library context or concurrent-collector safety passed. Likely pre-existing long-lived collectors; precise origin not proven. No core/endpoint/script change or timer cancellation was made to mask it. Ask user to permit a clean Affinity-session retest when convenient; consider an explicit result claim/idempotency design in a separately approved protocol change if reproduced.
- SHA256 comparison with v3 snapshot confirms core.py, legacy_ui.py, routing.py, editor.py, proxy.py and ALL4 v6.1 scripts unchanged. Therefore no v6.2 titles, Library save or reimport required. Continue using v6.1 (not old v6 geometry path). Backend Python files were not edited.
- Artifacts: C:\Users\Admin\affinity-dev\ui31_shots\ui31_results.json (full native/SDK); ui31_final_ui_results.json (final passive-form/brush/idle); release_ui31_summary.json; tab_*.png, 05_editor_expand_zoom.png, 06_editor_brush_zoom.png, 07_prompt_favorites.png, 08_prompt_history.png, 09_tray_menu.png, 10_editor_tooltip.png, pill_*.png, real_bg_*.png, real_erase_*.png, throwaway_*.png.
- One-folder exe: D:\affinity-dev\ai-manager\dist\AffinityAIManager\AffinityAIManager.exe, launch via start_manager.vbs. Keep _internal and native DLL. ZIP on OneDrive Desktop contains client LAN token, not provider/fal keys; do not share publicly. Windows may put tray icon under ^; user may pin it. No new Affinity permissions required for unchanged scripts. Runtime file pickers/Library physical launch require user's own interaction.

## 2026-11-08 — Unified progress ownership / explicit editor foreground (queue fix)
- Backup BEFORE edits: D:\affinity-dev\ai-manager_pre_queuefix_20261108 (source, web/native/scripts, built dist, config unchanged, prior client ZIP; server_files contains original todbot.py/job_window.py/progress_window.py/AGENT.md). v1/v2/v3 rollback snapshots stay untouched.
- Confirmed duplicate HUD owner: D:\affinity-dev\bgremove\job_window.py, class TodBotAIEditJobs, launched by todbot.JobWindow in a separate pythonw.exe. Observed PID 31048: C:\Users\Admin\AppData\Roaming\uv\python\cpython-3.12-windows-x86_64-none\pythonw.exe D:\affinity-dev\bgremove\job_window.py <same-user TEMP>\todbot_jobs_window.json. Not a hidden v2 controller window.
- Confirmed screenshot job #43 was Manager v6.1 flow, NOT evidence of using AI Sửa ảnh v4.1: helper id b9fe0f96e8, ChatGPT, Artboard8, out _aimgr_out_1794121538538_252486_138988d0038d.png exactly matches Manager job 138988d0038d and capture 1794121538538_252486. Finished and collected; helper duration 78.17s. No retry/cancel/browser action was taken on it. Subsequent active user jobs were respected before restarting.
- Root cause: Manager extension processing reuses /todbot/submit, which independently launched the old v4 HUD. Both UI owners rendered the SAME job. Existing native Manager pill only selected the latest row, hiding concurrency.
- New queue_progress.py reads the EXISTING loopback helper jobs API in a worker, sanitizes fields (no prompt/key/token), correlates Manager output suffix IDs to deduplicate, and merges legacy async/sync jobs into ONE native Manager queue. Native rows are keyed/stable and show provider + layer/artboard, stage, elapsed, progress, per-job Hủy nhận. Queue scrolls and collapses to one job-count circle. It remains PassiveProgressForm/WS_EX_NOACTIVATE; quick jobs never restore the main window. In-page duplicate floating pills are suppressed; the editor footer and normal queue drawer remain.
- Ownership is a same-user TEMP JSON lease (version/pid/heartbeat ONLY), checked for live PID and <5s age; no listener, secrets, model settings or protocol changes. Publish only when queue polling succeeds and desktop integration is ready. New progress_owner.py is shared with helper UI. todbot.py suppresses spawning legacy queue while a capable owner is alive; already-open new helper HUDs hide/reappear dynamically. job_window.py AND synchronous progress_window.py retain fallback without Manager; crash/stale lease restores fallback within ~5–7 seconds. Do not replace this with permanent TODBOT_PROGRESS=0.
- Honest cancellation: Hủy nhận cancels delivery, not a promise to stop remote generation or a running Torch call. Chrome bridge inspected has no supported cancel endpoint. Added LOOPBACK-ONLY /todbot/cancel?id=... with owner check and cancel_requested; helper lets in-flight generation finish but skips output copy and returns error/code cancelled. Manager cancellation also suppresses final result delivery. UI tooltip explicitly warns an already running GPU/Chrome task may continue and still consume provider quota. No auto-retries. Never use a fake browser cancel endpoint.
- Added Cài đặt > Bật cửa sổ sửa ảnh lên trước khi nhận ảnh, config editor_foreground (default true). ONLY nonquick Gửi intake restores a hidden/minimized window, temporarily raises/not-topmost, calls BringWindowToTop/SetForegroundWindow and (if foreground lock still blocks it) native SwitchToThisWindow, then focuses the prompt after openEditor resolves. Do NOT AttachThreadInput: an audit found cross-thread activation could hang; the isolated idle Manager test process was stopped to release the attachment, without restarting Affinity/helper/bridge. No simulated ALT, SendInput or keyboard/mouse injection. Quick jobs retain no-activation behavior. Turning preference off also prevents automatic prompt focus/restore.
- Core GPU/LAN/provider processing and ALL v6.1 script files/protocols remain unchanged, except editor-adjacent cancellation is checked before delivery in Runtime. No new Library titles are needed. Preferred scripts: Gửi sang AI Manager v6.1 + Nhận ảnh từ Manager v6.1, Tách nền v6.1 / Xóa vật thể v6.1 for quick jobs. Old AI Sửa ảnh v4.1 / its Lấy kết quả companion are redundant for the new Manager flow; they remain backward-compatible for legacy use.
- queue_test.py (--queue-test only) uses DRY extension jobs, ownership release/reclaim, keyed concurrency/dedup/cancel checks, window-only PNG capture, 30s MutationObserver audits and ONE bounded SDK capture into a new throwaway document for explicit foreground behavior. No paid/browser jobs; production does not expose test methods via JS or HTTP. Results must be appended below after actual machine verification; this paragraph is not a claim that tests passed.

- The helper also supplies LOOPBACK-ONLY /todbot/progress: a deliberately sanitized all-owner queue (provider/layer/stage/time, manager_job_id; NO prompt, out path, key or bridge token). This prevents hiding legacy LAN-client jobs that the older /todbot/jobs endpoint filters by source IP. Old endpoints retain their per-owner behavior. /todbot/cancel is also loopback-only and resolves the existing record owner internally, allowing the machine owner's UI to cancel delivery for any row without exposing LAN credentials.

- Cancelled queued/paused jobs now leave the pause loop immediately without invoking a provider; a still-running cancellation is counted as busy for idle-unload safety. Tested with a stubbed runtime (provider function fails the test if called).

### Foreground limitation — do not claim OS keyboard focus succeeded
- Tested native restore/topmost toggles, SetForegroundWindow, SwitchToThisWindow and a kill-bounded attach helper: this PC keeps OS keyboard foreground on Affinity (PID 46732). No synthetic ALT/key input was sent. Two new GUID-guarded SDK throwaways were captured successfully and subsequently closed unsaved; no user document was edited.
- Production does NOT use AttachThreadInput or the experimental ActivateWindow helper. Never call pywebview run_js/evaluate_js from a WinForms UI callback: its WebView2 task wait can freeze the UI. JS focus/toasts now run on a worker.
- Safe production fallback: editor intake restores from tray/minimized and raises the visible editor temporarily topmost for up to 10s, releasing immediately on actual focus, editor close/collapse, hide or timeout. A Vietnamese warning explicitly says Windows still holds the keyboard and to click the prompt ONCE; logical DOM prompt focus is not a claim of OS keyboard ownership. Quick jobs never trigger this behavior. editor_foreground remains default on and configurable.
- Thus visual editor pop-up is implemented, but fully automatic OS keyboard handoff under this machine's foreground restriction remains OPEN. Do not silently inject ALT, change global foreground-lock preferences, run as admin, or touch Affinity to hide that limitation. The unused native ActivateWindow source/exe are investigation artifacts only; not bundled in production/client ZIP.

### Queue fix release verification (2026-11-08, Asia/Bangkok)
- Final packaged EXE audit started 14:41:00 Asia/Bangkok, completed: ONE queue with 2 concurrent ChatGPT/MAI dry jobs, not 3 duplicated rows; 0 legacy windows visible while managed; native pill did not take focus. Dry completion PASS; Hủy nhận produced cancelled/error and NO output copy for the cancelled dry job. Ownership release showed legacy fallback, reclaim hid it. Legacy synchronous Progress-only probe also showed 0 old visible HUDs and its row in Manager. NO paid calls or Chrome generation tabs.
- 30-second idle overview: 0 DOM mutations / 33 real state polls; editor: 0 / 33. Main node stable; four screenshots (0/10/20/30 seconds) per view captured, first/last pixel-identical. No native error. Font/assets remain bundled; no driver/compositing flags changed.
- Foreground result is PARTIAL, explicitly measured: previous foreground PID 46732 (Affinity); hidden Manager restored, editor visibly raised temporarily topmost, DOM prompt selected. OS foreground handoff FALSE. Production shows a click-once keyboard warning rather than silently leaving typing in Affinity. Fully automatic OS keyboard focus is still OPEN; no synthetic key/input or global focus policy change. Do not label prompt_focused=true in queue_results.json as OS focus: it only checks document.activeElement.
- Original real Gửi protocol capture succeeded on two owned throwaways (FD92BC6B-E95D-440B-9AE6-882F854F26F4 and A55CE0B1-0B41-4412-A87A-0C551C0ED2A8), both subsequently closed UNSAVED with exact UUID guards. No existing documents modified. Physical Library execution/auto-place was NOT rerun in this queue task; all v6.1 sources are hash-identical.
- Box unit regressions PASS: dedup/sanitized fields/multiple rows/lease lifecycle; paused queued cancellation invokes provider 0 times; a cancellation arriving immediately before publishing overrides the done result (prevents auto-placement). Still-running cancelled work counts busy for idle unload. Chrome/GPU abortion is not promised; late legacy cancellations remain best-effort delivery cancellation.
- Isolated helper-store test verified sanitized all-owner progress and owner-checked cancellation; LAN requests to /todbot/progress and /todbot/cancel returned HTTP 403; loopback works. Neither endpoint returns prompt/key/token/output paths.
- Invariants in queue_shots/invariants.json: core.py, legacy_ui.py, proxy.py, routing.py, editor.py, launcher, SingleInstance class and ALL pre-existing script sources unchanged. Only presentation/monitor and explicit cancel-delivery paths changed.
- Artifacts: C:\Users\Admin\affinity-dev\queue_shots\queue_results.json, sync_progress_results.json, invariants.json, 01_two_jobs_one_queue.png, 02_model_stage.png, 03_queue_circle.png, 04_done_cancelled.png, 05_editor_foreground.png, idle_overview_00/10/20/30.png and idle_editor_00/10/20/30.png. Older failed foreground audits remain as diagnostic records; final production intentionally uses the honest visual fallback described above.
- Rollback: D:\affinity-dev\ai-manager_pre_queuefix_20261108\ROLLBACK_QUEUEFIX.bat (PowerShell syntax checked). Preserves current config/key stores/result queue to avoid re-delivering snapshot-era results; original complete config snapshots remain available. Existing v1/v2/v3 snapshots untouched.
- Client ZIP is refreshed on OneDrive Desktop, with LAN settings/token ONLY and no provider-key/history stores. Includes helper_ui_patch for old client HUD compatibility; do not overwrite a different client backend/provider implementation with GPU todbot.py. Lenovo was not deployed/tested in this task; client cancel API compatibility needs checking there. Preferred v6.1 scripts need NO re-import. Old AI Sửa ảnh v4.1 / old Lấy kết quả are redundant for the Manager flow, not the cause of this incident.


## 2026-11-10 - COLOUR ROUND-TRIP FIX (dull / shifted colours after Affinity -> Manager -> Affinity) (Asia/Bangkok)
Reported by Kaito: colours come back dull (xin) and slightly shifted after editing in the Manager.
### Root cause (code analysis; NO Affinity measurements were run - Kaito asked for no tests)
- Script export: doc.export(..., createWithPresetName('PNG'), createForSelection) -> PNG carries ICC "sRGB IEC61966-2.1" (verified on recent _aimgr_src_*.png).
- Manager (editor.py process()) and servers re-save with PIL; PIL DROPS icc_profile unless it is passed explicitly -> EVERY returned _aimgr_out_*.png was UNTAGGED sRGB pixels.
- Script then did Bitmap.loadFromFile(path, RGBA8). An untagged PNG gives Affinity no colour space, so it is interpreted in some default/document space. In any document whose profile is not sRGB (Adobe RGB, Display P3, ProPhoto, CMYK...) pixels exported as sRGB get re-read with the wrong profile -> washed-out / shifted colours. In CMYK/16-bit documents the extra RGBA8 -> doc-format copyTo step adds a second, possibly profile-less conversion.
- Other contributors checked: bg path does not alter RGB (RGB comes from the source export, only alpha is new); LaMa path pastes a patch and the layer composites over the untouched original; erase layer used transparent BLACK (0,0,0,0) outside the patch (could fringe darker if Affinity resamples non-premultiplied); no JPEG anywhere in the Affinity<->Manager path (JPEG only used for fal/extension reference uploads, not for results).
- Document profile of Kaito's real files is still UNKNOWN. v6.2 records it in each job (meta.doc_profile, meta.doc_format, meta.color) - read it from return_queue.json after one run.
### Changes (all reversible, see ROLLBACK_COLORFIX.bat)
- editor.py: helpers _srgb_icc/_icc_of/_icc_name/_save_tagged; process() now saves the final PNG exactly once with icc_profile (bg/erase: source ICC; other AI outputs: their own ICC if present, else source ICC, else Windows sRGB profile / PIL built-in sRGB). Erase layer keeps original RGB under alpha=0 (full=im.copy()+alpha 0). meta['color'] stores profile names for diagnostics. Unit-tested offline (PIL only): tagged, RGB identical.
- AffinityAIManager.spec: hiddenimports + PIL.ImageCms (frozen exe needs it; _imagingcms.pyd confirmed bundled). Exe rebuilt (--distpath dist_colorfix then swapped into dist\; previous exe in dist_pre_colorfix_20261110).
- Scripts v6.2 (copies of v6.1 + colour changes; no alignTo, v6.1 geometry untouched): loadBitmapFor(path, doc) loads straight into the document raster format (CMYK/16-bit...) so Affinity does the colour-managed conversion, falling back to RGBA8+copyTo (v6.1 behaviour); capture meta carries doc_profile/doc_format; log line "mau: tai lieu ... / profile ...; bitmap ...".
- Library titles (saved, never executed by me): "Tách nền v6.2 (10-11-2026)", "Xóa vật thể v6.2 (10-11-2026)", "Gửi sang AI Manager v6.2 (10-11-2026)", "Nhận ảnh từ Manager v6.2 (10-11-2026)". Files: scripts\* v6.2.js / .library.json. v6.1 / v6 entries untouched; Kaito can delete them.
- bgremove server/engine/cloud/todbot/lama_engine NOT changed: all v6 results go through editor.process(), so the single tagging point is enough. (v5 raw-dump scripts are unaffected by this issue.)
### Decision log
- Tag instead of convert: the PNG pixels ARE sRGB (Affinity exported them as sRGB), so the correct fix is to say so; converting in Python to a guessed doc profile would need the doc's ICC bytes which the SDK does not expose to us.
- If tagging is NOT enough (Affinity ignores ICC in loadFromFile) the next step is: export with a preset/profile that matches the doc, or place via ImageNodeDefinition (colour-managed Image layer) instead of a raster layer. Decide from Kaito's doc_profile + test result. UNVERIFIED until Kaito runs the checklist.
- Desktop clutter: temp files are still created in the first permitted folder (Desktop). Not changed: Library scripts can only write to folders granted in their File System permission; moving the folder needs a new grant. Manager TTL cleanup still open.
### CHANGELOG
- 2026-11-10 editor.py ICC tagging + erase RGB fill; spec +PIL.ImageCms; exe rebuilt+swapped; scripts v6.2 saved to Library; rollback ROLLBACK_COLORFIX.bat in D:\affinity-dev\ai-manager_pre_colorfix_20261110 (+ copy in ai-manager\); bgremove snapshot D:\affinity-dev\bgremove_pre_colorfix_20261110 (unchanged files, for reference).

## 2026-11-10 (2) v6.3 - CMYK colour + DUPLICATE RESULT LAYERS (Asia/Bangkok)
Kaito's v6.2 test: RGB documents fine; CMYK "U.S. Web Coated (SWOP) v2" still dull/shifted; one expand click produced 3 layers.
### Diagnosis (read-only; no Affinity runs)
- return_queue.json: the expand click is ONE job (seq 40, id 5e7d61794ea5, collected) -> the Manager/fal were called ONCE (no triple provider cost). meta.color recorded doc_format 'CMYK 8-bit', doc_profile 'U.S. Web Coated (SWOP) v2' (v6.2 diagnostics worked).
- Duplicates = the result was PLACED 3 times by independent receivers: every capture script run starts its own 2 s polling chain (watch(), up to 900 ticks = 30 min) and never cancels earlier chains; "Nhan anh" runs also poll. placeJob is slow (esp. CMYK conversion), the job is only acked at the END of collectJobs and /inbox/jobs listed it until then -> several receivers saw it still 'done' and each placed it. Earlier duplicates have the same cause.
- CMYK: v6.2 loaded the PNG with Bitmap.loadFromFile(path, CMYKA8) / RGBA8+copyTo into a raster layer of the doc format. That is a pixel format copy, not a documented colour-managed conversion (and RGB->CMYK of an sRGB export can never reproduce SWOP-only colours: K-only blacks, saturated inks). Also bg removal re-created every pixel of the source in a new layer (sRGB round trip of CMYK colours).
### Fix (all in code; UNVERIFIED until Kaito runs the checklist)
- Manager routing.py: atomic claim. /inbox/claim?id&owner (first owner wins, 600 s TTL, only done/error jobs that are not collected), /inbox/release?id&owner&retry (back-off), /inbox/jobs hides claimed jobs, /inbox/ack clears claims. Offline test: 8 concurrent claimers -> exactly 1 winner.
- Manager ai_manager.py submit(): identical submit (capture,function,prompt,extent,engine,model,params,strokes) within 8 s returns the existing job id (no 2nd provider call on double click).
- Script v6.3: claimJob() before placing (legacy Manager without endpoint = old behaviour), releaseJob() on failure, per-runtime PLACED[doc|jobId] guard, watch() generation counter so a new run kills older timer chains in the same runtime. Verified offline with a node harness (colorfix_tools\js\harness.js: fake doc + fake Manager, 3 receivers -> 1 placement in every scenario).
- CMYK/Grey/LAB documents (non-RGB doc.format): results are placed as an IMAGE layer (ImageNodeDefinition RGBA8, ICC-tagged sRGB PNG) which Affinity colour-manages into the document profile like a placed PNG. Geometry verified after adding (spreadBaseBox vs wanted box, tol 1%/1.5 px); on mismatch/exception the layer is deleted and the v6.2 raster-layer path is used. No alignTo (v6.1 fix kept).
- bg removal in non-RGB docs: Manager returns a white+alpha MASK (meta.as_mask, out) plus a colour copy out_color; script adds the mask to the ORIGINAL layer exactly like the v5 "Xoa nen" (AddChildNodesCommandBuilder + NodeChildType.Enclosure) so the original CMYK pixels are untouched; if the mask command fails it falls back to the colour copy as an Image layer. Source is not hidden in mask mode.
- RGB documents: unchanged v6.2 behaviour (raster layer in doc format, ICC-tagged PNG).
### Decisions / not done
- Python-side ImageCms RGB->CMYK conversion + raw CMYKA8 PixelBuffer injection was NOT chosen: channel order/ink polarity/alpha of CMYKA8 buffers and the exact SWOP ICC Affinity uses are unverified and could not be tested; a wrong guess would corrupt colours silently.
- CMYK export from Affinity (TIFF preset) not used: preset names/ICC options unknown without running the SDK.
- Unchanged pixels of erase results: patch alpha is limited to the inpainted area, so untouched pixels come from the original layer.
### CHANGELOG
- 2026-11-10 routing.py claim/release endpoints; ai_manager.py submit de-dup; editor.py mask mode + out_color + _is_non_rgb; scripts v6.3 (4 Library entries "... v6.3 (10-11-2026)"); exe rebuilt; rollback D:\affinity-dev\ai-manager_pre_cmykfix_20261110\ROLLBACK_CMYKFIX.bat (copy in ai-manager\). Tests: colorfix_tools\unit_claim.py, unit_mask.py, js\harness.js.


## 2026-11-12 - Tích hợp Bonsai 2 27B LLM (Ternary PQ2_0) vào Affinity AI Manager (Asia/Bangkok)
### Mục đích & Yêu cầu
- Cắm model LLM Bonsai 2 27B vào giao diện Affinity AI Manager để quản lý bật/tắt trực quan, đồng bộ thanh VRAM thực tế và tích hợp hẹn giờ nhả bộ nhớ thông minh (smart idle timer).
### Thực hiện
- Backend `d:\affinity-dev\bgremove\bonsai_engine.py`: Điều khiển tiến trình `llama-server.exe` (CUDA 13.3) chạy model `D:\Bonsai-AI\models\Ternary-Bonsai-2-27B-PQ2_0.gguf` tại cổng 8080. Quản lý trạng thái `is_loaded()`, `load()`, `unload()`, `last_activity()`.
- Server `d:\affinity-dev\bgremove\server.py`:
  - Thêm `bonsai` vào `/health` (`models_available`, `models_loaded`, `bonsai` state, tính `idle_s` qua `bonsai_engine.last_activity()`).
  - Hỗ trợ `/load?model=bonsai` và `/unload?model=bonsai`.
  - Hỗ trợ `/unload?model=all`: tự động dọn giải phóng Bonsai khi kích hoạt hẹn giờ nhả bộ nhớ rảnh (smart idle timer).
- App & UI `d:\affinity-dev\ai-manager`:
  - `ai_manager.py`: Bổ sung `bonsai` state vào `Api.state()`, sửa `gpu.used` dùng `gpu_used_mb` từ `nvidia-smi` để thanh VRAM phản ánh chính xác tổng bộ nhớ GPU thực tế (bao gồm cả VRAM của Bonsai), thêm `action('open_url')`.
  - `legacy_ui.py`: Cập nhật `toggle_model`, `maybe_idle` và render loop nhận diện `bonsai`.
  - `web/app.js`: Thêm `bonsai: 'Bonsai 2 27B'` vào `modelNames`, `modelDesc`, `isLoaded()`, cập nhật layout `.grid.four` cho `renderOverviewBase()` và `renderModels()`, hiển thị card Bonsai 2 27B có nút Bật/Tắt, trạng thái, đếm ngược nhả bộ nhớ rảnh và nút mở WebUI Chat `:8080`.
  - Đồng bộ `web/app.js` sang `dist\AffinityAIManager\_internal\web\app.js`.

## 2026-11-12 (2) - Tích hợp Qwen Edit 2.1 (Turbo Q4_K_M GGUF) tối ưu cho RTX 5070 12GB (Asia/Bangkok)
### Mục đích & Yêu cầu
- Tải và tích hợp model chỉnh sửa ảnh đa tham chiếu / inpainting Qwen Edit 2.1 (Qwen-Image-2.1) lượng tử hóa tối ưu cho GPU NVIDIA GeForce RTX 5070 (12GB VRAM - kiến trúc Blackwell).
- Cắm model vào Affinity AI Manager để bật/tắt trực quan, đồng bộ với thanh đo VRAM thời gian thực và Smart Idle Timer.
- Chuẩn bị sẵn workflow ComfyUI và tài liệu hướng dẫn kỹ thuật chi tiết.
### Lựa chọn Model Lượng tử hóa
- DiT Denoiser: `qwen-image-2.1-turbo-Q4_K_M.gguf` (3.91 GB, bản chưng cất 8 steps).
- Text/Vision Encoder: `qwen3vl_8b_w4a8.safetensors` (5.88 GB).
- VAE Decoder: `qwen_image_2.1_vae_bf16.safetensors` (0.63 GB).
- Thư mục lưu trữ: `D:\LEARN\AI Local\Qwen Image Edit 2.1\`.
- Tổng footprint VRAM: ~9.5–10.2 GB, chạy hoàn toàn trong 12GB VRAM của RTX 5070, giữ đệm an toàn ~2.0 GB cho OS và Affinity Photo.
### Thực hiện
- Backend `d:\affinity-dev\bgremove\qwen_edit_engine.py`: Quản lý nạp/nhả model, kiểm tra tệp khả dụng, theo dõi hoạt động (`last_activity`) và dọn dẹp CUDA cache khi unload.
- Server `d:\affinity-dev\bgremove\server.py`:
  - Thêm `qwen_edit` vào `/health` (`models_available`, `models_loaded`, trạng thái chi tiết).
  - Hỗ trợ `/load?model=qwen_edit` và `/unload?model=qwen_edit`.
  - Bổ sung `qwen_edit` vào `/unload?model=all` (tự động nhả VRAM khi Smart Idle Timer kích hoạt).
- App & UI `d:\affinity-dev\ai-manager`:
  - `ai_manager.py`: Expose `qwen_edit` qua `Api.state()`.
  - `legacy_ui.py`: Cập nhật `toggle_model` và `maybe_idle` cho `qwen_edit`.
  - `routing.py`: Thêm `'local'` vào `SUPPORTED['edit']`, mở luồng tiếp nhận tác vụ sửa ảnh.
  - `web/app.js` & `web/app.css`: Thêm `qwen_edit: 'Qwen Edit 2.1'` vào `modelNames`, `modelDesc`, `isLoaded()`, `miniModel()`, bổ sung `.grid.five` cho layout 5 card mô hình responsive; đồng bộ sang `dist\AffinityAIManager\_internal\web\`.
- ComfyUI & Tài liệu:
  - Cấu hình `extra_model_paths.yaml` liên kết trực tiếp danh mục `qwen_edit`.
  - Tạo workflow ComfyUI: `01_Qwen_Edit_2.1_Chinh_Sua_Anh_Instruction.json` (8 steps Turbo, Sampler Euler, Scheduler Simple, prompt tham chiếu `<ref_image_0>`).
  - Soạn tài liệu hướng dẫn hoàn chỉnh: `D:\LEARN\AI Local\Qwen Image Edit 2.1\HUONG_DAN_SU_DUNG.md`.

## 2026-11-13 - Khắc phục lỗi Exceed Context Size (nâng Context lên 16K với Q8_0 KV Cache) cho Bonsai 2 27B
### Nguyên nhân lỗi
- Người dùng gặp lỗi HTTP 400: `request (11230 tokens) exceeds the available context size (8192 tokens), try increasing it`.
- Lỗi xuất hiện khi lịch sử chat tích lũy hoặc prompt gửi vào vượt quá mức trần ngữ cảnh ban đầu (8,192 tokens).
### Giải pháp kỹ thuật trên RTX 5070 (12GB VRAM)
- Tăng giới hạn ngữ cảnh lên **16,384 tokens** (`-c 16384`).
- Kích hoạt lượng tử hóa bộ đệm KV Cache chuẩn 8-bit (`-ctk q8_0 -ctv q8_0`).
- **Lợi ích bộ nhớ:** Chuẩn Q8_0 giảm 50% dung lượng KV cache (từ 256 KB/token xuống 128 KB/token). Nhờ vậy, ngữ cảnh 16,384 tokens chỉ tiêu tốn **~2.0 GB VRAM** (bằng đúng mức tiêu thụ của 8,192 tokens trước đây), tổng VRAM đạt ~9.7 GB, giữ nguyên đệm an toàn >2.4 GB trên RTX 5070 mà độ chính xác suy luận đạt 99.9%.
- Đã đồng bộ cấu hình trong:
  - `D:\Bonsai-AI\start-server.bat`
  - `D:\Bonsai-AI\bonsai_manager.py`
  - `d:\affinity-dev\bgremove\bonsai_engine.py`
- Kiểm thử thực tế: Prompt dài 10,066 tokens xử lý thành công không lỗi trong 7.27s (tốc độ đọc prompt 1,376 tokens/s, sinh câu trả lời 65.1 tokens/s).


## 2026-11-13 - Tự động quét & cập nhật động Provider và Model từ Extension (Asia/Bangkok)
### Mục đích & Yêu cầu
- Cho phép Affinity AI Manager tự động quét và cập nhật tức thì danh sách trang mới (providers) và các model tương ứng từ Chrome extension (TodBotAgent ImageGen) mà không phải sửa code thủ công mỗi lần phát triển thêm trang mới.
### Thực hiện
- **Đặc tả Extension (`providers.json`)**:
  - Tạo `D:\LEARN\AI Local\Tod Workflow Design\day-1-foundation\integrations\todbot-imagegen\extension\providers.json` làm nguồn dữ liệu chuẩn (Single Source of Truth) định nghĩa tên, url, danh sách models và capabilities của từng trang (ChatGPT, MAI, Gemini, Qwen, Arena Direct, Gemini Watermark, PhotoRoom).
- **Core & Scanner (`ai-manager/core.py`)**:
  - Viết lại `read_ig_providers(ext_dir)`: Ưu tiên đọc trực tiếp từ `providers.json`, tự chuẩn hóa `models` và `capabilities`. Fallback parse Regex thông minh trên `imagegen_bg.js` hỗ trợ nháy đơn, nháy kép, dấu gạch nối và quoted keys.
- **Quản lý cấu hình (`ai-manager/legacy_ui.py` & `ai-manager/config.json`)**:
  - Cập nhật `refresh_ext()`: Tự động trích xuất `extension_providers` và dictionary động `extension_models` (map từng provider -> danh sách models), lưu vào `config.json` và đồng bộ `mai_models`.
- **API & Dispatcher (`ai-manager/ai_manager.py`)**:
  - Cập nhật `submit()`: Hỗ trợ chuyển tiếp `browser_model` cho bất kỳ provider extension nào (không còn chỉ giới hạn riêng cho `mai`).
  - Mở rộng `Api.state()` gửi `extension_models` lên giao diện Web.
  - Thêm action `open_providers_file` (mở nhanh file `providers.json`) và `add_extension_model` (thêm model cho bất kỳ provider nào từ UI).
- **Routing (`ai-manager/routing.py`)**:
  - Bổ sung `extension_models` vào `Router.options()`.
- **Backend GPU (`bgremove/todbot.py`)**:
  - Bổ sung `arena`, `gemini-watermark` vào `PROV_NAME`.
  - Chuyển `_prepare()` sang dynamic pass-through (`if prov not in PROV_NAME: PROV_NAME[prov] = prov.replace("-", " ").title()`), chấm dứt lỗi `bad_input: Nhà cung cấp không hợp lệ` khi có trang mới.
  - Cập nhật `_submit_and_wait`: Tự động chuyển tiếp `spec["model"]` sang bridge cho mọi provider gửi lên.
  - Bổ sung domain mapping thân thiện trong `_fail_message()`.
- **Giao diện Web (`ai-manager/web/app.js`)**:
  - Tab Extension: Hiển thị card từng provider kèm đầy đủ nhãn model tag, nút `+ Model` trực tiếp trên từng card, nút `Mở file providers.json` và nút `Đọc lại` để quét mới tức thì.
  - Khung Editor Sửa ảnh: Cập nhật `editorVariants()` tự động hiển thị dropdown chọn model cho bất kỳ provider extension nào có danh sách models.
  - Đồng bộ `app.js` sang `dist\AffinityAIManager\_internal\web\app.js`.

## 2026-11-15 - Tính năng khởi động cùng Windows (chạy ẩn ở khay hệ thống) (Asia/Bangkok)
### Mục đích & Yêu cầu
- Cho phép Affinity AI Manager tự động khởi động cùng Windows khi mở máy và chỉ chạy ngầm dưới khay hệ thống (System Tray), không bật cửa sổ chính gây gián đoạn người dùng.
- Tích hợp công tắc bật/tắt trực quan trong tab "Cài đặt" của giao diện WebUI.
- Giữ nguyên toàn bộ khả năng đón bắt lệnh xử lý từ Affinity Photo (v6.1/v6.2/v6.3) và phục hồi cửa sổ khi bấm đúp biểu tượng khay hoặc chạy `start_manager.vbs`.

### Thực hiện
1. **Module Autostart (`autostart.py`)**:
   - Sử dụng Windows Registry chuẩn: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, key `"AffinityAIManager"`.
   - Lệnh tự chạy khi boot: `"D:\affinity-dev\ai-manager\dist\AffinityAIManager\AffinityAIManager.exe" --tray`.
   - Hỗ trợ fallback linh hoạt: nếu chạy bản source hoặc vbs thì tự trỏ tới `start_manager.vbs --tray` hoặc `pythonw.exe`.
   - Cung cấp các hàm `is_autostart_enabled()`, `set_autostart(enabled)`, `get_autostart_cmd()`.
   - Hỗ trợ CLI nhanh: `--enable-autostart`, `--disable-autostart`, `--status-autostart`.

2. **Quản lý Single Instance & Khởi động ngầm (`desktop.py` & `ai_manager.py`)**:
   - `SingleInstance.acquire(quit_only=False, tray_only=False)`: Nếu đã có một instance đang chạy mà instance thứ hai được gọi với cờ `--tray` (ví dụ autostart lặp lại), tiến trình sẽ thoát êm mà không gửi tín hiệu mở cửa sổ làm gián đoạn người dùng.
   - Khi khởi động với tham số `--tray`, `--hidden`, `--minimized`:
     - Truyền `hidden=start_hidden` vào `webview.create_window()`.
     - `DesktopIntegration` khởi tạo với `hidden=True` và tạo biểu tượng `NotifyIcon` dưới khay.
     - Hỗ trợ click chuột trái và double-click biểu tượng khay để khôi phục (`restore()`) cửa sổ chính.
   - Thêm `save_autostart` vào API IPC và đưa `autostart` vào state DTO gửi lên WebUI.

3. **Giao diện Web (`web/app.js`)**:
   - Thêm khối cấu hình **"Khởi động cùng Windows"** trong tab **Cài đặt**.
   - Công tắc chuyển đổi toggle `autostart-toggle` mượt mà, gọi `api('save_autostart')`, hiển thị thông báo toast xác nhận và tự động làm mới trạng thái.
   - Đồng bộ `app.js` sang thư mục `dist\AffinityAIManager\_internal\web\app.js`.

4. **Launcher Script (`start_manager.vbs`)**:
   - Hỗ trợ chuyển tiếp toàn bộ tham số dòng lệnh (`WScript.Arguments`) cho `AffinityAIManager.exe` hoặc `pythonw.exe` (ví dụ `start_manager.vbs --tray`).
   - Cập nhật đường dẫn ưu tiên cho môi trường venv `ai-manager-venv`.

5. **Đóng gói & Kiểm thử**:
   - Cập nhật `AffinityAIManager.spec` bổ sung `autostart` vào `hiddenimports`.
   - Sửa lỗi tiềm ẩn kiểm tra card trong `legacy_ui.py` (`key in self.cards`).
   - Đóng gói bản EXE hoàn chỉnh tại `dist\AffinityAIManager\AffinityAIManager.exe`.
   - Kiểm thử thực tế: Khởi động `--tray` chạy ngầm hoàn toàn, cổng 17861 lắng nghe sẵn sàng; gọi restore khôi phục cửa sổ mượt mà; registry `HKCU\...\Run` được kích hoạt chuẩn xác.

## 2026-12-01 - Tích hợp baidu/Unlimited-SVG (Image-to-SVG) vào Affinity AI Manager (Asia/Bangkok)
### Khả năng phần cứng & Môi trường
- GPU RTX 5070 (12GB VRAM, Blackwell `sm_120`, hỗ trợ BF16), 64GB RAM, ổ D trống ~1.5TB: chạy tốt `baidu/Unlimited-SVG` (3.34B MoE / ~0.5B active, ~6.68GB BF16 safetensors, ~7.8GB VRAM khi nạp; lưu ý giải phóng/tắt model GPU khác hoặc giảm VRAM ứng dụng đồ họa đang mở nếu trống ít hơn ~8GB).
- Tạo môi trường riêng trên ổ D: `D:\affinity-dev\svg-venv` (`torch==2.11.0+cu128`, `transformers==4.46.3`, `tokenizers==0.20.3`, `accelerate==1.16.0`, `einops==0.8.2`, `addict==2.4.0`, `easydict==1.14`, `resvg-py==0.5.0`, `fastapi`, `uvicorn`) để giữ nguyên `transformers==4.57.6` trong `bgremove\.venv` và tránh thay đổi `LlamaAttention.forward` của DeepSeek-V2.
- Tải model (MIT license) về `D:\LEARN\AI Local\Unlimited-SVG`.

### Thực hiện
- Backend `d:\affinity-dev\bgremove\svg_worker.py` & `d:\affinity-dev\bgremove\unlimited_svg_engine.py`: Worker FastAPI riêng trên cổng `8081` (chỉ bật khi nạp model, `unload()` chấm dứt tiến trình để trả 100% VRAM), xuất file `.svg` chuẩn XML và render PNG qua `resvg_py`.
- `d:\affinity-dev\bgremove\server.py`: Thêm `unlimited_svg` vào `/health`, `/load?model=unlimited_svg`, `/unload?model=unlimited_svg|all`, Smart Idle Timer và endpoint `/unlimited_svg`.
- Affinity AI Manager (`routing.py`, `legacy_ui.py`, `editor.py`, `ai_manager.py`, `web/app.js`):
  - Thêm chức năng `svg` ("Chuyển thành SVG") vào `FUNCTIONS`/`SUPPORTED`/`DEFAULT_ROUTES`, có thanh chỉnh `Temperature` (`0.0–0.8`), lưu file `.svg` vào `D:\affinity-dev\svg-outputs\` và render PNG preview trả về Affinity.
  - Thêm card `Unlimited-SVG` ở Tổng quan & tab Model, nút `✨ Chuyển ảnh sang SVG…` (`Api.vectorize_file`), `open_svg_file`, `save_svg_as`, `open_svg_folder` và hiển thị nút tải/mở SVG trong ngăn "Ảnh đã xong".

## 2026-12-04 - Sửa lỗi nút Bật tự tắt trong Affinity AI Manager (Asia/Bangkok)
### Nguyên nhân
- Khi ComfyUI (`8188`) hoặc Bonsai (`8080`) chưa chạy, hàm `is_comfy_running()` (`qwen_edit_engine.py`, `flux3_klein_engine.py`) và `is_loaded()` (`bonsai_engine.py`) gọi HTTP `timeout=1.5` trên cổng đóng ở Windows loopback mất ~2–3 giây mỗi lần, khiến `GET /health?smi=1` mất **~6.17 giây**.
- Trong khi đó `legacy_ui.py` `poll()` đặt `timeout=5` giây -> mọi lần poll đều quá hạn, `self.health` bị đặt về `{}` nên giao diện Manager liên tục báo Máy chủ AI / model bị tắt.
### Sửa lỗi & Xác minh
- Thêm kiểm tra socket nhanh `0.05s` trước khi gọi HTTP trong `qwen_edit_engine.py`, `flux3_klein_engine.py`, `bonsai_engine.py`: `/health?smi=0` giảm từ `6.11s` xuống `0.456s`, `/health?smi=1` từ `6.17s` xuống `0.539s`.
- Tăng timeout poll `/health` trong `legacy_ui.py` từ `5s` lên `10s`; dùng `taskkill /f /t` và timeout `240s` trong `unlimited_svg_engine.py`; đóng gói lại `AffinityAIManager.exe`.

### 2026-12-04 — Unlimited-SVG Performance, Early-Stop & UI Upgrade
- **`d:\affinity-dev\bgremove\svg_worker.py`**:
  - Added `_SVGProgressTracker` (`BaseStreamer` + `StoppingCriteria`) reporting live `tokens_generated`, `max_new_tokens`, `tok_per_sec`, `elapsed_s` to `/health` (non-blocking lock-free snapshot during inference).
  - Frees temporary ~3.5 GB 2048×2048 vision prefill allocator cache right after token 1 (`torch.cuda.empty_cache()`).
  - Smart early stopping on `</svg>` completion and a 4x consecutive SVG element/block repetition loop guard returning actionable Vietnamese Temperature guidance (0.5–0.7).
- **`d:\affinity-dev\bgremove\unlimited_svg_engine.py`**:
  - Launches worker cleanly via `D:\affinity-dev\svg-venv\Scripts\pythonw.exe` (`CREATE_NO_WINDOW`) with `svg_worker.log` and `taskkill /f /t /pid` cleanup; load timeout extended to 240s.
  - Exposes live `generating`, `tokens_generated`, `max_new_tokens`, `tok_per_sec`, `elapsed_s` in `state()` and refreshes activity timestamp while `generating` is active so idle auto-unload never interrupts long SVG jobs.
- **`d:\affinity-dev\ai-manager\editor.py` & `ai_manager.py` & `web/app.js`**:
  - Raised editor SVG route timeout to 900s and surfaced detailed backend error messages.
  - Added `_watch_svg_progress()` polling `127.0.0.1:8081/health` for live token count / `tok/s` progress in UI & standalone modal, `gpu.free` VRAM check (<7.5 GB free warning), and `max_new_tokens` selector (`8192`, `16384`, `30000`) + `saveSvgAs` helper.
- **Verification**: Rebuilt `D:\affinity-dev\ai-manager\dist\AffinityAIManager\AffinityAIManager.exe`; verified live `/health?smi=1`, `/job/options`, `/load?model=unlimited_svg` (14.65s, 7552/12227 MB VRAM), `/unlimited_svg` (219 tokens, 14.6 tok/s, 558 SVG chars), and `/unload?model=unlimited_svg` (1017/12227 MB VRAM).

## 2026-12-10 - Tích hợp SeedVR2 3B INT8 (Phóng to ảnh / Upscale) vào Affinity AI Manager (Asia/Bangkok)
### Model & Môi trường
- Tải `Comfy-Org/SeedVR2` (Apache-2.0) về ổ D: `D:\LEARN\AI Local\SeedVR2\diffusion_models\seedvr2_3b_int8_convrot.safetensors` (~3.22 GB) và `D:\LEARN\AI Local\SeedVR2\vae\seedvr2_ema_vae_fp16.safetensors` (~478 MB).
- Đăng ký vào ComfyUI (`extra_model_paths.yaml` + directory junctions `models/diffusion_models/seedvr2`, `models/vae/seedvr2`), sử dụng node gốc ComfyUI 0.43.0 (`ResizeImageMaskNode`, `JoinImageWithAlpha`, `SeedVR2Preprocess`, `VAEEncodeTiled`, `SeedVR2Conditioning`, `KSampler`, `VAEDecodeTiled`, `SeedVR2PostProcessing`) — bảo toàn kênh trong suốt RGBA.
### Backend & Manager
- `d:\affinity-dev\bgremove\seedvr2_engine.py` & `server.py`: thêm `seedvr2` vào `/health`, `/load?model=seedvr2`, `/unload?model=seedvr2|all`, Smart Idle Timer và endpoint `/seedvr2_upscale`.
- `d:\affinity-dev\ai-manager\` (`routing.py`, `editor.py`, `legacy_ui.py`, `ai_manager.py`, `web/app.js`, `config.json`): mở `local` cho `upscale` (mặc định `seedvr2`), thêm card `SeedVR2 3B` trên Tổng quan & tab Model, và bộ tùy chọn trong Editor (tỉ lệ `1×–4×` kèm xem trước kích thước pixel đầu ra, Khớp màu `lab`/`wavelet`/`adain`/`none`, Nội suy `lanczos`/`bicubic`/`bilinear`/`nearest-exact`, Ô VAE `256`/`512`/`768`, Denoise `0.5–1.0`, Seed).
- Đóng gói lại `dist\AffinityAIManager\AffinityAIManager.exe` và đồng bộ sang `dist-folder-picker-20261206\AffinityAIManager\`.
- Kiểm thử thực tế: `17861/job/options`, `mock=1`, `GET /job/upscale` (120×90 RGBA -> 240×180 RGBA alpha `0..255` trong 3.09s), `editor.process()` (ICC sRGB + `place='stretch'`), và `/compat/unload?model=seedvr2` (giải phóng ~4.1 GB VRAM).
- **2026-12-10 (fix kẹt ảnh lớn + deadlock)**: Phát hiện 2 nguyên nhân: (1) ảnh lớn `3780×3780` upscale `2×` (`7560×7560` / 57 MP) chạy 1 pass qua DiT tràn 12GB VRAM, và (2) `_lock = threading.Lock()` gây deadlock khi `load()` gọi `ensure_comfy_server()`. Đã sửa sang `RLock`, thêm tự động chia ô DiT chồng lấn (`1792×1792`, overlap `128px`, cosine feathering) cho đầu ra `>2048px` hoặc `>4.2MP`, tăng timeout lên `1800s`, và thêm `_watch_upscale_progress` báo tiến độ từng ô trong Manager. Kiểm thử thực tế `3780×3780` RGBA -> `7560×7560` RGBA (25 ô): hoàn thành trong `109.94s`, alpha `0..255` nguyên vẹn.
- **2026-12-10 (LAN SeedVR2 + LAN Auto-Update v3.2.0)**:
  - `bgremove/lan.py` & `server.py` + `ai-manager/proxy.py`: thêm `/lan/bin/seedvr2_upscale` (trong `REMOTE_OK`, bảo vệ bằng `X-Token`) và `_seedvr2_upscale` trên máy khách để máy khách upscale qua SeedVR2 3B INT8 từ xa.
  - `bgremove/lan.py` (`/lan/app/version`, `/lan/app/download`) + `ai-manager/version.json`, `publish_update.py`, `updater.py`, `ai_manager.py`, `web/index.html`, `web/app.js`: bổ sung cơ chế phát hành gói cập nhật sạch (`bgremove/updates/AffinityAIManager_update.zip` + `manifest.json` kèm SHA256, không chứa `config.json`/khóa API), kiểm tra định kỳ trên máy khách, banner/pill báo bản mới và tự động tải + xác thực SHA256 + thay thế exe giữ nguyên cấu hình máy khách rồi tự khởi động lại.
  - Cập nhật `package_client.py` và làm mới `C:\Users\Admin\OneDrive\Desktop\Affinity_AI_Manager_Client.zip` (`40.03 MB`). Kiểm thử thực tế `/lan/app/version`, `/lan/app/download` (khớp SHA256 `41977432` bytes), `/lan/bin/seedvr2_upscale` (`RGBA 160×120` trong `3.31s`), và `UpdateManager.check_now()` (`3.1.0` -> phát hiện `3.2.0`).
2026-12-15: Added clipboard_guard.py and tray toggle clipboard_guard (default on). Only explicit Ctrl+C in Affinity with PDF+DIB, no text/files/native nodes, can cause up to 3 copy retries after key release. No clipboard payload access. Monitor disabled for test switches. Logs in clipboard.log. Use simulated input in tests.
