// Affinity AI Manager v6.3 — capture only. All editing controls live in Manager.
// No IP/provider/key configuration here. Old scripts remain available for rollback.
const MODE = 'capture';
const QUICK_FUNCTION = 'erase';
const TITLE = 'AI Manager';
const SERVER = 'http://127.0.0.1:17861';
const REMOTE = false;
const SIM = null;
const OWNER = Date.now().toString(36) + Math.floor(Math.random() * 1e9).toString(36);   // v6.3 receiver id for atomic claims
const MAX_SEL=1, MAX_REFS=5, MASK_SIDE=2048, PAD=0.15;
const R_ = o => o ? {x:o.x,y:o.y,width:o.width,height:o.height}:null;
class UserError extends Error {}
const { Document, FileExportOptions, FileExportArea } = require('/document.js');
const { app } = require('/application.js');
const { File, fs } = require('/fs.js');
const { HttpRequest, RequestMethod } = require('/network.js');
const { Bitmap, RasterFormat } = require('/rasterobject.js');
const { RasterNodeDefinition } = require('/nodes.js');
const { Transform } = require('/geometry.js');
const { Environment, EnvironmentPermission } = require('/environment.js');

function log(s){console.log('[AI Manager] '+s);}
function alertMsg(s){if(globalThis.__AIE_NO_ALERT){log(s);return;}try{app.alert(s,TITLE)}catch(e){log(s)}}
function provName(p){return 'Manager';}
function networkError(){return new UserError('Mở Affinity AI Manager trước, rồi chạy lại. Kiểm tra quyền Network của script.');}
function serverDownMsg(){return 'Chưa kết nối được Manager trên máy này. Nhấp đúp start_manager.vbs hoặc AffinityAIManager.exe, rồi chạy lại.';}
function isDenied(e) {
    if (!e) return false;
    try {
        const { ErrorCode } = require('affinity:common');
        if (ErrorCode && e.errorCode !== undefined &&
            (e.errorCode === ErrorCode.PERMISSION_DENIED || e.errorCode === ErrorCode.NOT_ALLOWED)) return true;
    } catch (_) {}
    return /PERMISSION_DENIED|NOT_ALLOWED/i.test(String(e.message || e));
}
function fsRoots() { try { return (Environment.fileSystemRoots || []).map(String).filter(Boolean); } catch (e) { return []; } }
function deskPath() { try { return String(app.userDesktopPath || ''); } catch (e) { return ''; } }
function fsHowto(extraDirs) {
    const desk = deskPath();
    return 'Cách bật (làm 1 lần):\n' +
        '1) Edit > Settings > Scripting: tick "Access the file system"; ở mục "File System access" bấm Add và chọn ĐÚNG thư mục:\n' +
        '     ' + (desk || 'Desktop') + '\n' +
        (/OneDrive/i.test(desk) ? '   (Desktop của bạn nằm trong OneDrive – thêm "C:\\Users\\...\\Desktop" thường sẽ KHÔNG có tác dụng.)\n' : '') +
        (extraDirs && extraDirs.length ? '   Thư mục đang được phép: ' + extraDirs.join(', ') + '\n' : '') +
        '2) Mở cửa sổ Scripts, mở script này trong Script Editor, ở "Script permissions" tick "File System" và "Network", Save.\n' +
        'Rồi chạy lại script.';
}
function fsError(detail, roots) { return new UserError('Affinity không cho script ghi/đọc file tạm (' + detail + ').\n\n' + fsHowto(roots)); }
function pickTempDir() {
    let allowed = true;
    try { allowed = Environment.hasPermission(EnvironmentPermission.FileSystem); } catch (e) {}
    const roots = fsRoots().filter(r => !/\\AppData\\/i.test(r));
    if (!allowed) throw fsError('script chưa có quyền "File System"', roots);
    if (globalThis.__AIE_TMPDIR) return { dir: globalThis.__AIE_TMPDIR, roots };
    const desk = deskPath();
    const norm = x => String(x).replace(/[\\/]+$/, '');
    const low = x => norm(x).toLowerCase();
    const cands = [];
    const add = d => { if (d && !cands.some(c => low(c) === low(d))) cands.push(norm(d)); };
    if (desk && roots.some(r => low(desk).startsWith(low(r)))) add(desk);
    roots.forEach(add);
    add(desk);
    const tried = [];
    for (const base of cands) {
        const sub = base + '\\.ai_temp';
        try { if (!fs.exists(sub)) fs.createDirectory(sub); } catch (_) {}
        const testDirs = fs.exists(sub) ? [sub, base] : [base];
        for (const dir of testDirs) {
            const p = dir + '\\_aiedit_probe_' + Date.now() + '.tmp';
            try {
                const f = File.create(p, 'wb');
                try { f.write(new ArrayBuffer(4), 4); } finally { f.close(); }
                try { fs.remove(p); } catch (e) {}
                globalThis.__AIE_TMPDIR = dir;
                return { dir, roots };
            } catch (e) { tried.push(dir + ' → ' + (isDenied(e) ? 'bị chặn' : (e && e.message || e))); }
        }
    }
    throw fsError(tried.length ? 'đã thử: ' + tried.join('; ') : 'không có thư mục nào được phép', roots);
}
function loadBitmap(path) {
    try { return Bitmap.loadFromFile(path, RasterFormat.RGBA8); }
    catch (e) { if (isDenied(e)) throw fsError((e.message || e) + ' khi đọc ' + path); throw e; }
}
// v6.2: load straight into the document's raster format (CMYK/16-bit/...) so Affinity does its own colour-managed
// conversion from the tagged PNG; fall back to RGBA8 + copyTo (v6.1 behaviour) if that is not possible.
function loadBitmapFor(path, doc) {
    let fmt = null; try { fmt = docFormat(doc); } catch (e) {}
    if (fmt !== null && isRgbDoc(doc) && _fv(fmt) !== _fv(RasterFormat.RGBA8)) {
        try { const b = Bitmap.loadFromFile(path, fmt); if (b && _fv(b.format) === _fv(fmt)) return b; }
        catch (e) { if (isDenied(e)) throw fsError((e.message || e) + ' khi dọc ' + path); log('nạp theo định dạng tài liệu không được, dùng RGB8: ' + (e && e.message || e)); }
    }
    return loadBitmap(path);
}
function docProfileName(doc) {
    try { const n = doc.colourProfile.name; if (n) return String(n); } catch (e) {}
    try { const n = doc.colourProfileName; if (n) return String(n); } catch (e) {}
    return null;
}
function cleanup(paths) { for (const p of paths) { try { if (p && fs.exists(p)) fs.remove(p); } catch (e) {} } }

function httpGet(url, timeoutSec, headers) {
    const rq = HttpRequest.create(url, RequestMethod.Get);
    rq.setTimeoutInSec(timeoutSec);
    if (headers) for (const k of Object.keys(headers)) rq.setHeaderValue(k, headers[k]);
    const res = rq.do();
    const r = res && res.response;
    const code = r && r.statusCode;
    const status = code && code.value !== undefined ? code.value : code;
    let body = '';
    try { body = String(r.content); } catch (e) {}
    return { status, body };
}
function apiGet(path, timeoutSec) {
    let r;
    try { r = httpGet(SERVER + path, timeoutSec); }
    catch (e) { if (isDenied(e)) throw networkError(); return null; }
    try { return JSON.parse(r.body); } catch (e) { return { _status: r.status }; }
}
const q = o => Object.keys(o).filter(k => o[k] !== undefined && o[k] !== null && o[k] !== '')
    .map(k => k + '=' + encodeURIComponent(String(o[k]))).join('&');
const ERR_PREFIX = {
    bridge_offline: 'Bridge TodBotAgent chưa chạy.',
    no_worker: 'Extension TodBotAgent ImageGen chưa kết nối.',
    login: 'Cần đăng nhập / xử lý tài khoản.',
    timeout: 'Quá thời gian chờ.',
    bad_input: 'Dữ liệu không hợp lệ.',
};

// ---- hệ màu tài liệu (CMYK/16-bit/LAB...) -------------------------------------
const _fv = x => (x !== null && typeof x === 'object' && 'value' in x) ? x.value : x;
const FMT_NAMES = { 0: 'RGB 8-bit', 1: 'RGB 16-bit', 2: 'Xám 8-bit', 3: 'Xám 16-bit', 4: 'CMYK 8-bit', 5: 'LAB 16-bit', 9: 'RGB 32-bit' };
function docFormat(doc) { try { const f = doc.format; if (f !== undefined && f !== null) return f; } catch (e) {} return RasterFormat.RGBA8; }
function docFormatName(doc) { const v = _fv(docFormat(doc)); return FMT_NAMES[v] || ('định dạng #' + v); }
function newRasterDef(doc, bmp) {
    const fmt = docFormat(doc);
    const def = RasterNodeDefinition.create(fmt);
    let b = bmp;
    if (_fv(bmp.format) !== _fv(fmt)) {
        b = Bitmap.create(bmp.width, bmp.height, fmt);
        bmp.copyTo(b, { x: 0, y: 0, width: bmp.width, height: bmp.height }, 0, 0);
    }
    def.bitmap = b;
    return def;
}
function step(name, fn, extra) {
    try { return fn(); }
    catch (e) {
        if (e instanceof UserError) throw e;
        throw new UserError('Bước "' + name + '" thất bại: ' + (e && e.message || e) + (extra ? '\n' + extra() : ''));
    }
}
function nodeKind(n) {
    if (n.isGroupNode) return 'Group';
    if (n.isImageNode) return 'Ảnh';
    if (n.isRasterNode) return 'Pixel';
    if (n.isTextNode || /Text/.test(Object.prototype.toString.call(n))) return 'Chữ';
    return String(Object.prototype.toString.call(n)).replace(/^\[object |Node\]$|\]$/g, '') || 'Layer';
}
function nodeName(n) { const d = String(n.userDescription || '').trim(); return d || nodeKind(n); }
function boxOf(n) {
    let b = null;
    try { b = n.spreadVisibleBox; } catch (e) {}
    if (!b || !(b.width > 0 && b.height > 0)) { try { b = n.spreadBaseBox; } catch (e) {} }
    if (!b || !(b.width > 0 && b.height > 0)) throw new UserError('Layer/group đang chọn không có vùng hiển thị (trống hoặc bị ẩn).');
    return { x: b.x, y: b.y, width: b.width, height: b.height };
}
function targets(doc) {
 const nodes=[...doc.selection.nodes];
 if(nodes.length!==1)throw new UserError('Chọn đúng 1 layer hoặc 1 group trong bảng Layers. Muốn sửa nhiều layer: gom thành group trước. Ảnh tham khảo được thêm trong Manager.');
 return nodes;
}
function baseName(p) { return String(p).split(/[\\/]/).pop(); }
function shortText(s, n) { s = String(s).replace(/\s+/g, ' ').trim(); return s.length > n ? s.slice(0, n - 1) + '…' : s; }
function docInfo(doc) {
    const g = f => { try { const v = f(); return v === undefined || v === null ? '' : String(v); } catch (e) { return ''; } };
    return { sid: g(() => doc.sessionUuid), pid: g(() => doc.persistentUuid), title: g(() => doc.title), path: g(() => doc.path) };
}
function sameDoc(d, m) {
    if (!m) return false;
    if (m.doc_sid && d.sid && m.doc_sid === d.sid) return true;
    if (m.doc_pid && d.pid && m.doc_pid === d.pid) return true;
    return !!(m.doc_path && d.path && m.doc_path.toLowerCase() === d.path.toLowerCase());
}
function spreadsOf(doc) { try { return [...doc.spreads]; } catch (e) { return []; } }
function idxInParent(n) { let i = 0, p = n; try { while ((p = p.previousSibling)) i++; } catch (e) {} return i; }
function nodeAddr(doc, node) {
    const path = [], names = [];
    let n = node, guard = 0;
    while (n && !n.isSpreadNode && guard++ < 64) { path.unshift(idxInParent(n)); names.unshift(nodeName(n)); n = n.parent; }
    let si = -1;
    if (n) spreadsOf(doc).forEach((s, i) => { try { if (si < 0 && s.isSameNode(n)) si = i; } catch (e) {} });
    return { spread_idx: si, path, names };
}
function walk(n, fn, depth) {
    if ((depth || 0) > 40) return;
    let kids = [];
    try { kids = [...n.children]; } catch (e) {}
    for (const c of kids) { fn(c); walk(c, fn, (depth || 0) + 1); }
}
function findNode(doc, m) {
    const sp = spreadsOf(doc);
    const saved=(globalThis.__aiManagerSources||{})[m.capture_id];
    if(saved){let found=null;for(const s of sp)walk(s,n=>{try{if(n.isSameNode(saved))found=n;}catch(e){}});if(found)return {node:found,how:'sdk-reference'};return {node:null,how:'source-removed'};}
    const spread = sp[m.spread_idx] || null;
    // 1) đúng địa chỉ cũ + đúng tên/loại
    if (spread && Array.isArray(m.path)) {
        let n = spread, ok = true;
        for (const i of m.path) {
            let kids = []; try { kids = [...n.children]; } catch (e) {}
            if (!kids[i]) { ok = false; break; }
            n = kids[i];
        }
        if (ok && n && nodeName(n) === m.node_name && nodeKind(n) === m.kind) return { node: n, how: 'path' };
    }
    // 2) tìm theo tên + loại, gần khung cũ nhất
    let best = null, bd = Infinity, matches=0;
    const cx = m.box ? m.box.x + m.box.width / 2 : 0, cy = m.box ? m.box.y + m.box.height / 2 : 0;
    const scan = s => walk(s, n => {
        if (nodeName(n) !== m.node_name || nodeKind(n) !== m.kind) return;matches++;
        let b = null; try { b = boxOf(n); } catch (e) { return; }
        const d = Math.hypot(b.x + b.width / 2 - cx, b.y + b.height / 2 - cy) + Math.abs(b.width - (m.box ? m.box.width : 0));
        if (d < bd) { bd = d; best = n; }
    });
    if (spread) scan(spread);
    if (!best) sp.forEach(s => { if (s !== spread) scan(s); });
    if (best && matches===1 && bd<1) return { node: best, how: 'name-and-bounds' };
    return { node: null, spread: spread || sp[0] || null, how: 'top' };
}

// ---- đặt ảnh kết quả thành layer mới -----------------------------------------------------
function addAtTop(doc, spread, def) {
    const { AddChildNodesCommandBuilder } = require('/commands.js');
    const N = require('/nodes.js');
    const b = AddChildNodesCommandBuilder.create();
    b.setInsertionTarget(spread);
    b.addNode(def);
    doc.executeCommand(b.createCommand(true, N.NodeChildType.Main));
    let nn = null; try { nn = [...doc.selection.nodes][0] || null; } catch (e) {}
    if (!nn || nodeName(nn) !== def.userDescription) {
        try { nn = [...spread.children].filter(c => nodeName(c) === def.userDescription).pop() || nn; } catch (e) {}
    }
    return nn;
}
function alignTo(doc, nn, want) {
    try {
        const F = nn.spreadBaseBox;
        const off = Math.abs(F.x - want.x) + Math.abs(F.y - want.y) + Math.abs(F.width - want.width) + Math.abs(F.height - want.height);
        if (F.width > 0 && F.height > 0 && off > 0.5) {
            const T = Transform.createTranslate(want.x, want.y).multiply(Transform.createScale(want.width / F.width, want.height / F.height))
                .multiply(Transform.createTranslate(-F.x, -F.y));
            const { Selection } = require('/selections.js');
            doc.applyTransform(T, Selection.create(doc, [nn]));
        }
    } catch (e) { log('bỏ qua căn chỉnh: ' + (e && e.message || e)); }
}
function isRgbDoc(doc) { try { const v = _fv(docFormat(doc)); return v === 0 || v === 1 || v === 9; } catch (e) { return true; } }
function docKey(doc) { try { const d = docInfo(doc); return String(d.sid || '') + '|' + String(d.pid || '') + '|' + String(d.title || ''); } catch (e) { return 'doc'; } }
const PLACED = (globalThis.__aimPlaced = globalThis.__aimPlaced || {});          // per-JS-runtime guard: job id placed once per document
function claimJob(j) {          // atomic claim in Manager: only ONE receiver may place a job
    const cl = apiGet('/inbox/claim?' + q({ id: j.id, owner: OWNER }), 5);
    if (!cl) return false;                    // Manager busy/offline: try next tick
    if (cl.ok === false) return true;         // old Manager without /inbox/claim: legacy behaviour
    return !!cl.claimed;
}
function releaseJob(j) { try { apiGet('/inbox/release?' + q({ id: j.id, owner: OWNER, retry: 20 }), 5); } catch (e) {} }
function boxOK(F, W) {
    if (!F || !W) return false;
    const tol = d => Math.max(1.5, 0.01 * Math.abs(d));
    return Math.abs(F.x - W.x) <= tol(W.width) && Math.abs(F.y - W.y) <= tol(W.height) &&
           Math.abs(F.width - W.width) <= tol(W.width) && Math.abs(F.height - W.height) <= tol(W.height);
}
function deleteNodeSafe(doc, nn) {
    try { const { DocumentCommand } = require('/commands.js'); const { Selection } = require('/selections.js');
        doc.executeCommand(DocumentCommand.createDeleteSelection(Selection.create(doc, [nn]), true)); }
    catch (e) { log('kh\u00f4ng xo\u00e1 \u0111\u01b0\u1ee3c layer l\u1ec7ch: ' + (e && e.message || e)); }
}
// v6.3 colour: CMYK / Grey / LAB documents get an Image layer (RGBA8, ICC-tagged sRGB). Affinity colour-manages Image layers
// into the document profile at render/export time (same as placing a PNG), instead of a raw RGBA8->CMYK pixel copy.
function newImageDef(bmp) {
    const N = require('/nodes.js');
    const def = N.ImageNodeDefinition.create(RasterFormat.RGBA8);
    def.bitmap = bmp;
    return def;
}
function addMaskTo(doc, node, def) {   // same command as the verified v5 "Xo\u00e1 n\u1ec1n" mask: Enclosure child -> original pixels untouched
    const { AddChildNodesCommandBuilder } = require('/commands.js');
    const N = require('/nodes.js');
    const b = AddChildNodesCommandBuilder.create();
    b.setInsertionTarget(node);
    b.addNode(def);
    doc.executeCommand(b.createCommand(false, N.NodeChildType.Enclosure));
}
function placeLayer(doc, f, bmp, xf, want, desc, rgbDoc) {
    if (!rgbDoc) {
        try {
            const def = newImageDef(bmp); def.userDescription = desc; def.transform = xf;
            const nn = f.node ? addAbove(doc, f.node, def) : (f.spread ? addAtTop(doc, f.spread, def) : null);
            if (!nn) throw new Error('kh\u00f4ng th\u00eam \u0111\u01b0\u1ee3c layer \u1ea2nh');
            const F = nn.spreadBaseBox;
            if (boxOK(F, want)) return { nn, mode: 'image' };
            log('layer \u1ea2nh l\u1ec7ch khung (' + JSON.stringify(R_(F)) + ' so v\u1edbi ' + JSON.stringify(R_(want)) + '), xo\u00e1 v\u00e0 d\u00f9ng layer pixel');
            deleteNodeSafe(doc, nn);
        } catch (e) { log('\u0111\u1eb7t layer \u1ea2nh kh\u00f4ng \u0111\u01b0\u1ee3c, d\u00f9ng layer pixel: ' + (e && e.message || e)); }
    }
    const def = newRasterDef(doc, bmp);
    def.userDescription = desc;
    def.transform = xf;
    const nn = f.node ? addAbove(doc, f.node, def) : (f.spread ? addAtTop(doc, f.spread, def) : null);
    if (!nn) throw new Error('kh\u00f4ng th\u00eam \u0111\u01b0\u1ee3c layer');
    return { nn, mode: 'raster' };
}
function placeJob(doc, j) {
    const m = j.meta || {};
    const isSel = !!m.sel;
    const B = isSel ? m.sel.crop : m.box;
    if (!B || !(B.width > 0 && B.height > 0)) throw new Error('thi\u1ebfu khung \u0111\u1eb7t \u1ea3nh');
    const rgbDoc = isRgbDoc(doc);
    const wantMask = !!m.as_mask && !rgbDoc;
    const f = findNode(doc, m);
    if (!f.node) throw new Error('Layer g\u1ed1c \u0111\u00e3 \u0111\u1ed5i t\u00ean/v\u1ecb tr\u00ed ho\u1eb7c kh\u00f4ng c\u00f2n. Ch\u01b0a \u0111\u1eb7t \u1ea3nh \u0111\u1ec3 tr\u00e1nh nh\u1ea7m t\u00e0i li\u1ec7u.');
    const targetSpread = spreadsOf(doc)[m.spread_idx];
    if (targetSpread && !doc.currentSpread.isSameNode(targetSpread)) doc.currentSpread = targetSpread;
    function geom(bmp) {
        const iw = bmp.width, ih = bmp.height;
        let sx = B.width / iw, sy = B.height / ih, tx = B.x, ty = B.y;
        if (!isSel && m.place !== 'stretch') {
            const s = Math.min(sx, sy); sx = sy = s;
            tx = B.x + (B.width - iw * s) / 2; ty = B.y + (B.height - ih * s) / 2;
        }
        return { iw, ih, xf: Transform.createTranslate(tx, ty).multiply(Transform.createScale(sx, sy)), want: { x: tx, y: ty, width: iw * sx, height: ih * sy } };
    }
    const desc = 'AI s\u1eeda (' + provName(j.provider) + (isSel ? ', v\u00f9ng ch\u1ecdn' : '') + '): ' + shortText(m.prompt_short || j.prompt_short || '', 40);
    let bmp = loadBitmapFor(j.out, doc);
    let g = geom(bmp), nn = null, mode = 'raster';
    try { log('m\u00e0u: t\u00e0i li\u1ec7u ' + docFormatName(doc) + ' / ' + (docProfileName(doc) || '?') + '; bitmap ' + _fv(bmp.format) + (wantMask ? '; ch\u1ebf \u0111\u1ed9 m\u1eb7t n\u1ea1' : '')); } catch (e) {}
    if (wantMask) {
        try {
            const def = newRasterDef(doc, bmp); def.userDescription = 'M\u1eb7t n\u1ea1 t\u00e1ch n\u1ec1n (AI)'; def.transform = g.xf;
            addMaskTo(doc, f.node, def);
            nn = f.node; mode = 'mask';
        } catch (e) {
            const alt = (!REMOTE && j.out_color && fs.exists(j.out_color)) ? j.out_color : null;
            log('kh\u00f4ng th\u00eam \u0111\u01b0\u1ee3c m\u1eb7t n\u1ea1 (' + (e && e.message || e) + ')' + (alt ? ', d\u00f9ng \u1ea3nh m\u00e0u thay th\u1ebf' : ''));
            if (!alt) throw new Error('Kh\u00f4ng th\u00eam \u0111\u01b0\u1ee3c m\u1eb7t n\u1ea1 v\u00e0o layer g\u1ed1c: ' + (e && e.message || e));
            bmp = loadBitmap(alt); g = geom(bmp);
        }
    }
    if (!nn) {
        const r = placeLayer(doc, f, bmp, g.xf, g.want, desc, rgbDoc);
        nn = r.nn; mode = r.mode;
        // v6.1: keep PNG pixel transform; alpha-content bounds must never be stretched (no alignTo).
        if (m.hide && !isSel && f.node) {
            try { const { DocumentCommand } = require('/commands.js'); const { Selection } = require('/selections.js');
                doc.executeCommand(DocumentCommand.createSetVisibility(Selection.create(doc, [f.node]), false)); }
            catch (e) { log('kh\u00f4ng \u1ea9n \u0111\u01b0\u1ee3c layer g\u1ed1c: ' + (e && e.message || e)); }
        }
    }
    return { name: nn.userDescription, how: f.how, mode, box: R_(nn.spreadBaseBox), img: g.iw + 'x' + g.ih };
}
// Place every finished result of the open document once (atomic claim per job id).
function collectJobs(doc, jobs) {
    const r = { placed: [], errors: [], failed_place: [], active_here: 0, active_other: 0, done_other: [], acks: [] };
    const d = doc ? docInfo(doc) : null;
    for (const j of (jobs || [])) {
        const m = j.meta || {};
        if (!m.doc_sid && !m.doc_pid) continue;                       // không phải việc của script này
        const mine = d && sameDoc(d, m);
        if (j.status === 'active') { if (mine) r.active_here++; else r.active_other++; continue; }
        if (!mine) { if (j.status === 'done') r.done_other.push(m.doc_title || '?'); continue; }
        const label = '#' + j.seq + ' ' + provName(j.provider) + ' · ' + shortText(m.node_name || '', 24);
        if (j.status === 'error') { if (!claimJob(j)) continue; r.errors.push(label + ': ' + (ERR_PREFIX[j.code] ? ERR_PREFIX[j.code] + ' ' : '') + (j.error || 'lỗi')); r.acks.push(j.id); continue; }
        if (j.status !== 'done') continue;
        if (PLACED[docKey(doc) + '|' + j.id]) { r.acks.push(j.id); continue; }
        if (!claimJob(j)) continue;
        if (REMOTE) {   // LAN: tải kết quả từ máy chủ về file tạm trên máy này
            try { j.out = lanFetchResult(j); j.out_exists = true; }
            catch (e) { r.failed_place.push(label + ': ' + (e && e.message || e)); releaseJob(j); continue; }
        }
        if (!j.out_exists) { r.failed_place.push(label + ': không thấy file kết quả ' + j.out); continue; }
        try {
            const p = placeJob(doc, j);
            r.placed.push(Object.assign({ id: j.id, label }, p));
            PLACED[docKey(doc) + '|' + j.id] = 1;
            cleanup([j.out, j.out_color, (j.out||'').replace(/\.png$/i, '.prompt.txt'), (j.out||'').replace(/\.png$/i, '.mask.png'), m.capture_input, m.capture_mask, m.capture_manifest]);
            r.acks.push(j.id);if(m.capture_id && globalThis.__aiManagerSources)delete globalThis.__aiManagerSources[m.capture_id];
        } catch (e) { r.failed_place.push(label + ': ' + (e && e.message || e)); releaseJob(j); if (REMOTE) cleanup([j.out, j.out_color, (j.out||'').replace(/\.png$/i, '.prompt.txt'), (j.out||'').replace(/\.png$/i, '.mask.png')]); }
    }
    if (r.acks.length) apiGet('/inbox/ack?' + q({ ids: r.acks.join('|') }), 15);
    return r;
}
function hasPixelSelection(doc) {
    try { const rs = doc.rasterSelection; return !rs.isSelectNone && !rs.isSelectAllOrNone; } catch (e) { return false; }
}
function inter(a, b) {
    const x = Math.max(a.x, b.x), y = Math.max(a.y, b.y);
    const w = Math.min(a.x + a.width, b.x + b.width) - x, h = Math.min(a.y + a.height, b.y + b.height) - y;
    return w > 0 && h > 0 ? { x, y, width: w, height: h } : null;
}
// SDK không đọc được khung/mặt nạ của vùng chọn pixel -> tạo 1 layer pixel tạm phủ khung layer gốc,
// tô trắng TRONG vùng chọn (Fill), đọc khung hiển thị của nó (= khung vùng chọn), xuất PNG làm mặt nạ, xoá layer tạm.
function selectionMask(doc, node, B, maskPath, roots) {
    const N = require('/nodes.js');
    const { DocumentCommand } = require('/commands.js');
    const { Selection } = require('/selections.js');
    const { Colour } = require('/colours.js');
    const DOM = require('affinity:dom');
    let BM = DOM.BlendMode; try { BM = require('/blendmodeinterface.js').BlendMode || BM; } catch (e) {}
    const spread = node.spread || spreadsOf(doc)[0];
    const long = Math.max(B.width, B.height);
    const k = Math.min(1, 6000 / long);                       // bitmap tạm tối đa 6000 px cạnh dài
    const bw = Math.max(1, Math.ceil(B.width * k)), bh = Math.max(1, Math.ceil(B.height * k));
    const def = N.RasterNodeDefinition.create(docFormat(doc));
    def.bitmap = Bitmap.create(bw, bh, docFormat(doc));
    def.userDescription = '_aiedit_mask_tmp';
    def.transform = Transform.createTranslate(B.x, B.y).multiply(Transform.createScale(B.width / bw, B.height / bh));
    let tmp = null;
    try {
        tmp = addAtTop(doc, spread, def);
        if (!tmp || nodeName(tmp) !== '_aiedit_mask_tmp') throw new Error('không tạo được layer tạm');
        doc.executeCommand(DocumentCommand.createRasterFill(Selection.create(doc, [tmp]), DOM.RasterFillMode.Colour,
            Colour.createRGBA8({ r: 255, g: 255, b: 255, alpha: 255 }), 1, BM.Normal));
        let V = null; try { V = tmp.spreadVisibleBox; } catch (e) {}
        const M = V && V.width > 0 && V.height > 0 ? inter(V, B) : null;
        if (!M) throw new UserError('Vùng chọn pixel không nằm trên layer/group đang sửa.\nChọn lại vùng (hoặc bỏ chọn: Ctrl+D để sửa cả layer) rồi chạy lại.');
        const km = Math.min(1, MASK_SIDE / Math.max(V.width, V.height));
        const msz = { width: Math.max(1, Math.round(V.width * km)), height: Math.max(1, Math.round(V.height * km)) };
        doc.selection = Selection.create(doc, [tmp]);
        try { doc.export(maskPath, FileExportOptions.createWithPresetName('PNG'), FileExportArea.createForSelection(doc.selection), msz); }
        catch (e) { if (isDenied(e)) throw fsError((e.message || e) + ' khi xuất ' + maskPath, roots); throw e; }
        if (!fs.exists(maskPath)) throw new Error('không tạo được file mặt nạ');
        return { mask_box: R_(V), sel_box: M };
    } finally {
        if (tmp) { try { doc.executeCommand(DocumentCommand.createDeleteSelection(Selection.create(doc, [tmp]), true)); } catch (e) { log('không xoá được layer tạm: ' + e.message); } }
    }
}
function cropBox(M, B) {
    const p = Math.max(8, PAD * Math.max(M.width, M.height));
    const x = Math.max(B.x, M.x - p), y = Math.max(B.y, M.y - p);
    return { x, y, width: Math.min(B.x + B.width, M.x + M.width + p) - x, height: Math.min(B.y + B.height, M.y + M.height + p) - y };
}
function addAbove(doc, node, def) {
    try { doc.selection = node; } catch (e) {}
    doc.addNode(def);
    const nn = [...doc.selection.nodes][0];
    if (!nn) return null;
    try {
        const { DocumentCommand, NodeMoveType, NodeChildType } = require('/commands.js');
        const { Selection } = require('/selections.js');
        doc.executeCommand(DocumentCommand.createMoveNodes(Selection.create(doc, [nn]), node, NodeMoveType.After, NodeChildType.Main));
    } catch (e) { log('không chuyển được layer lên trên: ' + (e && e.message || e)); }
    try { doc.selection = nn; } catch (e) {}
    return nn;
}
function restoreSelection(doc, nodes) {
    try { const { Selection } = require('/selections.js'); doc.selection = Selection.create(doc, nodes); } catch (e) {}
}

function getQueue(){const j=apiGet('/inbox/jobs',2);if(!j||!j.ok)throw new UserError(serverDownMsg());return j.jobs||[];}
function collectCurrent(){const doc=Document.current;if(!doc)return {placed:[]};let nodes=[];try{nodes=[...doc.selection.nodes]}catch(e){}const r=collectJobs(doc,getQueue());if(r.placed.length)restoreSelection(doc,nodes);return r;}
function writeJson(path,obj){const f=File.create(path,'wb');try{f.writeStringAsUtf8(JSON.stringify(obj))}finally{f.close()}}
function capture(){
 const doc=Document.current;if(!doc)throw new UserError('Mở tài liệu và chọn một layer/group trước.');
 const nodes=targets(doc);const node=nodes[0];const B=boxOf(node);const {dir,roots}=pickTempDir();
 const id=Date.now()+'_'+Math.floor(Math.random()*1e6);const input=dir+'\\_aimgr_src_'+id+'.png';const output=dir+'\\_aimgr_out_'+id+'.png';const mask=dir+'\\_aimgr_mask_'+id+'.png';const manifest=dir+'\\_aimgr_capture_'+id+'.json';
 let sm=null;const selected=hasPixelSelection(doc);if(QUICK_FUNCTION==='erase'&&!selected)throw new UserError('Hãy tạo vùng chọn quanh vật thể cần xóa, rồi chạy lại script.');
 try{
  if(selected){const s=selectionMask(doc,node,B,mask,roots);sm={crop:B,mask_box:s.mask_box,sel_box:s.sel_box};}
  doc.selection=node;const scale=Math.min(1,8000/Math.max(B.width,B.height));
  doc.export(input,FileExportOptions.createWithPresetName('PNG'),FileExportArea.createForSelection(doc.selection),{width:Math.max(1,Math.round(B.width*scale)),height:Math.max(1,Math.round(B.height*scale))});
  const di=docInfo(doc),ad=nodeAddr(doc,node);const meta={capture_id:id,capture_input:input,capture_mask:selected?mask:'',capture_manifest:manifest,doc_profile:docProfileName(doc),doc_format:docFormatName(doc),doc_sid:di.sid,doc_pid:di.pid,doc_path:di.path,doc_title:di.title,spread_idx:ad.spread_idx,path:ad.path,names:ad.names,node_name:nodeName(node),kind:nodeKind(node),box:B,place:'stretch',hide:false,sel:sm};
  globalThis.__aiManagerSources=globalThis.__aiManagerSources||{};globalThis.__aiManagerSources[id]=node;
  writeJson(manifest,{id,input,output,mask:selected?mask:'',meta,function:QUICK_FUNCTION,quick:true});
  const j=apiGet('/inbox/capture?'+q({manifest}),4);if(!j||!j.ok)throw new UserError((j&&j.error)||serverDownMsg());
  log('Đã gửi tác vụ nhanh. Manager xử lý ở nền, ảnh sẽ tự về.');
 }finally{restoreSelection(doc,nodes);}
}
function watch(){
 const {setTimeout}=require('/timers.js');let count=0;const gen=(globalThis.__aimGen=(globalThis.__aimGen||0)+1);
 function tick(error){
  if(error||gen!==globalThis.__aimGen)return;try{const r=collectCurrent();if(r.placed.length)console.log('AUTO_PLACED '+r.placed.length)}catch(e){}
  if(++count<900)globalThis.__aiManagerTimer=setTimeout(2000,tick);
 }
 // SDK timer uses (milliseconds, callback), verified on a disposable doc.
 globalThis.__aiManagerTimer=setTimeout(2000,tick);
}
try{
 const opts=apiGet('/job/options',2);if(!opts||!opts.ok)throw new UserError(serverDownMsg());
 const r=collectCurrent();
 if(MODE==='capture'){capture();watch();}
 else if(!r.placed.length)alertMsg('Chưa có ảnh xong cho tài liệu này. Bạn có thể tiếp tục làm việc; kết quả vẫn được giữ trong Manager.');
 globalThis.__AIMGR_LAST={ok:true,placed:r.placed.length};
}catch(e){globalThis.__AIMGR_LAST={ok:false,error:String(e.message||e)};alertMsg(String(e.message||e));}
