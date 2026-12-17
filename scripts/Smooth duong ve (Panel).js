// ============================================================================
//  Smooth đường vẽ (Panel)  —  Affinity 3.3 script  (thay thế Smooth tool)
//  • Thanh trượt "Mức smooth" 0–100 (0 = gần như giữ nguyên, 100 = rất mượt)
//  • Phạm vi: Toàn bộ hình  |  Chỉ các điểm đang chọn (chọn node bằng Node Tool)
//  • Giảm bớt điểm (fit Bézier theo sai số gắn với thanh trượt), Làm mượt tay cầm,
//    Giữ góc nhọn thật, giữ path kín/mở, nhiều subpath, Shape -> Curves trên bản sao
//  • Không phá huỷ: nhân bản -> smooth bản sao -> ẩn bản gốc (tuỳ chọn ghi đè)
//  Không cần quyền File system / Networking.
// ============================================================================
(function () {
'use strict';
const TITLE = 'Smooth đường vẽ';
// ---- SMOOTH CORE (thuần JS, không phụ thuộc Affinity) ----------------------------------
// Subpath: { closed:bool, nodes:[{p:{x,y}, hin:{x,y}, hout:{x,y}}] }  (hin/hout tuyệt đối; = p nếu không có tay cầm)
// opts: { strength 0..100, reduce:bool, handles:bool, keepCorners:bool, L: kích thước tham chiếu, sel: Set chỉ số node | null }
const SM = (function () {
    const V = (x, y) => ({ x, y });
    const add = (a, b) => V(a.x + b.x, a.y + b.y), sub = (a, b) => V(a.x - b.x, a.y - b.y);
    const mul = (a, k) => V(a.x * k, a.y * k), dot = (a, b) => a.x * b.x + a.y * b.y;
    const len = a => Math.hypot(a.x, a.y), dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
    const norm = a => { const l = len(a); return l > 1e-12 ? V(a.x / l, a.y / l) : V(0, 0); };
    const lerp = (a, b, t) => V(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t);
    function bez(p0, c1, c2, p3, t) {
        const u = 1 - t, a = u * u * u, b = 3 * u * u * t, c = 3 * u * t * t, d = t * t * t;
        return V(a * p0.x + b * c1.x + c * c2.x + d * p3.x, a * p0.y + b * c1.y + c * c2.y + d * p3.y);
    }
    function segPts(n0, n1) { return [n0.p, n0.hout, n1.hin, n1.p]; }
    function segLenApprox(s) { let L = 0, prev = s[0]; for (let i = 1; i <= 8; i++) { const q = bez(s[0], s[1], s[2], s[3], i / 8); L += dist(prev, q); prev = q; } return L; }

    function params(strength, L) {
        const s = Math.max(0, Math.min(100, strength)) / 100;
        return {
            L,
            sigma: L * (0.0025 + 0.02 * s + 0.026 * s * s),   // độ rộng làm mượt
            tol: L * (0.0005 + 0.004 * s + 0.002 * s * s),     // sai số cho phép khi giảm điểm
        };
    }

    // Lấy mẫu một chuỗi node mở (nodes[0..n-1], các đoạn i->i+1). Trả về pts + chỉ số mẫu của từng node.
    function sampleOpen(nodes, h) {
        const pts = [nodes[0].p], at = [0];
        for (let i = 0; i < nodes.length - 1; i++) {
            const s = segPts(nodes[i], nodes[i + 1]);
            const k = Math.max(1, Math.min(400, Math.ceil(segLenApprox(s) / h)));
            for (let j = 1; j <= k; j++) pts.push(bez(s[0], s[1], s[2], s[3], j / k));
            at.push(pts.length - 1);
        }
        return { pts, at };
    }
    // Lấy mẫu lại đều theo chiều dài cung; trả về pts mới và hàm map tham số cung -> chỉ số
    function cumLen(pts) { const c = [0]; for (let i = 1; i < pts.length; i++) c.push(c[i - 1] + dist(pts[i - 1], pts[i])); return c; }
    function resample(pts, n, closed) {
        const P = closed ? pts.concat([pts[0]]) : pts;
        const c = cumLen(P), T = c[c.length - 1];
        if (T < 1e-9) return { pts: pts.slice(), T: 0, c };
        const m = closed ? n : n + 1, out = [];
        let j = 0;
        for (let i = 0; i < m; i++) {
            const d = closed ? T * i / n : T * i / n;
            while (j < c.length - 2 && c[j + 1] < d) j++;
            const seg = c[j + 1] - c[j];
            out.push(lerp(P[j], P[j + 1], seg > 1e-12 ? (d - c[j]) / seg : 0));
        }
        if (!closed) out[out.length - 1] = P[P.length - 1];
        return { pts: out, T, c };
    }
    function gaussKernel(sig) {
        const r = Math.max(1, Math.ceil(sig * 3)), k = []; let s = 0;
        for (let i = -r; i <= r; i++) { const v = Math.exp(-(i * i) / (2 * sig * sig)); k.push(v); s += v; }
        return { k: k.map(v => v / s), r };
    }
    // Làm mượt Gauss. Mở: đệm phản xạ qua điểm đầu/cuối (giữ nguyên điểm đầu/cuối và hướng).
    function gauss(pts, sig, closed) {
        const n = pts.length;
        if (sig < 0.3 || n < 3) return pts.slice();
        const { k, r } = gaussKernel(Math.min(sig, closed ? n / 3 : n));
        const get = i => {
            if (closed) return pts[((i % n) + n) % n];
            if (i < 0) { const q = pts[Math.min(n - 1, -i)]; return V(2 * pts[0].x - q.x, 2 * pts[0].y - q.y); }
            if (i >= n) { const q = pts[Math.max(0, 2 * (n - 1) - i)]; return V(2 * pts[n - 1].x - q.x, 2 * pts[n - 1].y - q.y); }
            return pts[i];
        };
        const out = new Array(n);
        for (let i = 0; i < n; i++) {
            let x = 0, y = 0;
            for (let j = -r; j <= r; j++) { const q = get(i + j), w = k[j + r]; x += q.x * w; y += q.y * w; }
            out[i] = V(x, y);
        }
        if (!closed) { out[0] = pts[0]; out[n - 1] = pts[n - 1]; }
        return out;
    }
    // Bù co rút (twicing một phần) cho hình kín: x + a*(x - G(x)) với a nhỏ
    function smoothPts(pts, sig, closed) {
        const g = gauss(pts, sig, closed);
        if (!closed) return g;
        // giữ diện tích: co giãn quanh trọng tâm theo căn bậc hai tỉ lệ diện tích
        const area = P => { let a = 0; for (let i = 0; i < P.length; i++) { const p = P[i], q = P[(i + 1) % P.length]; a += p.x * q.y - q.x * p.y; } return a / 2; };
        const A0 = Math.abs(area(pts)), A1 = Math.abs(area(g));
        if (A0 < 1e-9 || A1 < 1e-9) return g;
        const f = Math.sqrt(A0 / A1); if (!(f > 0.8 && f < 1.25)) return g;
        let cx = 0, cy = 0; for (const p of g) { cx += p.x; cy += p.y; } cx /= g.length; cy /= g.length;
        return g.map(p => V(cx + (p.x - cx) * f, cy + (p.y - cy) * f));
    }

    // ---- Schneider curve fitting (Graphics Gems 1990) ----
    function fitCubic(d, first, last, t1, t2, tol, out, depth) {
        const n = last - first + 1;
        if (n === 2 || depth > 40) {
            const dd = dist(d[first], d[last]) / 3;
            out.push([d[first], add(d[first], mul(t1, dd)), add(d[last], mul(t2, dd)), d[last]]);
            return;
        }
        let u = chordParam(d, first, last);
        let b = genBez(d, first, last, u, t1, t2);
        let e = maxErr(d, first, last, b, u);
        if (e.err <= tol) { out.push(b); return; }
        if (e.err <= tol * 16) {
            for (let it = 0; it < 6; it++) {
                u = reparam(d, first, last, u, b);
                b = genBez(d, first, last, u, t1, t2);
                e = maxErr(d, first, last, b, u);
                if (e.err <= tol) { out.push(b); return; }
            }
        }
        let sp = e.idx; if (sp <= first) sp = first + 1; if (sp >= last) sp = last - 1;
        const tc = norm(sub(d[Math.max(first, sp - 1)], d[Math.min(last, sp + 1)]));
        fitCubic(d, first, sp, t1, tc, tol, out, depth + 1);
        fitCubic(d, sp, last, mul(tc, -1), t2, tol, out, depth + 1);
    }
    function chordParam(d, f, l) {
        const u = [0]; for (let i = f + 1; i <= l; i++) u.push(u[i - f - 1] + dist(d[i], d[i - 1]));
        const T = u[u.length - 1] || 1; return u.map(v => v / T);
    }
    function genBez(d, f, l, u, t1, t2) {
        const p0 = d[f], p3 = d[l];
        let c00 = 0, c01 = 0, c11 = 0, x0 = 0, x1 = 0;
        for (let i = 0; i < u.length; i++) {
            const t = u[i], s = 1 - t, b1 = 3 * t * s * s, b2 = 3 * t * t * s, b0 = s * s * s, b3 = t * t * t;
            const a1 = mul(t1, b1), a2 = mul(t2, b2);
            c00 += dot(a1, a1); c01 += dot(a1, a2); c11 += dot(a2, a2);
            const tmp = sub(d[f + i], add(mul(p0, b0 + b1), mul(p3, b2 + b3)));
            x0 += dot(a1, tmp); x1 += dot(a2, tmp);
        }
        const det = c00 * c11 - c01 * c01;
        let al = 0, ar = 0;
        if (Math.abs(det) > 1e-12) { al = (x0 * c11 - x1 * c01) / det; ar = (c00 * x1 - c01 * x0) / det; }
        const seg = dist(p0, p3), eps = 1e-6 * seg;
        if (al < eps || ar < eps || al > seg * 2 || ar > seg * 2) { al = ar = seg / 3; }
        return [p0, add(p0, mul(t1, al)), add(p3, mul(t2, ar)), p3];
    }
    function maxErr(d, f, l, b, u) {
        let err = 0, idx = Math.floor((f + l) / 2);
        for (let i = f + 1; i < l; i++) { const q = bez(b[0], b[1], b[2], b[3], u[i - f]); const e = dist(q, d[i]); if (e > err) { err = e; idx = i; } }
        return { err, idx };
    }
    function reparam(d, f, l, u, b) {
        const q1 = [mul(sub(b[1], b[0]), 3), mul(sub(b[2], b[1]), 3), mul(sub(b[3], b[2]), 3)];
        const q2 = [mul(sub(q1[1], q1[0]), 2), mul(sub(q1[2], q1[1]), 2)];
        return u.map((t, i) => {
            const p = d[f + i], q = bez(b[0], b[1], b[2], b[3], t);
            const s = 1 - t;
            const d1 = add(add(mul(q1[0], s * s), mul(q1[1], 2 * s * t)), mul(q1[2], t * t));
            const d2 = add(mul(q2[0], s), mul(q2[1], t));
            const num = dot(sub(q, p), d1), den = dot(d1, d1) + dot(sub(q, p), d2);
            if (Math.abs(den) < 1e-12) return t;
            const r = t - num / den; return (r >= 0 && r <= 1) ? r : t;
        });
    }
    function tangentAt(d, i, dir, span) { // hướng tiếp tuyến từ mẫu i theo hướng dir (+1/-1)
        const n = d.length; let j = i, acc = 0;
        for (let k = 0; k < span && j + dir >= 0 && j + dir < n; k++) { acc += dist(d[j], d[j + dir]); j += dir; }
        return norm(sub(d[j], d[i]));
    }
    // Fit một dãy điểm mở -> danh sách bezier
    function fitOpen(d, tol, tanSpan, t1, t2) {
        if (d.length < 2) return [];
        const out = [];
        fitCubic(d, 0, d.length - 1, t1 || tangentAt(d, 0, 1, tanSpan), t2 || tangentAt(d, d.length - 1, -1, tanSpan), tol, out, 0);
        return out;
    }

    // ---- góc nhọn: góc ngoặt đo ở thang w (theo chiều dài cung) ----
    function turnAt(pts, c, i, w, closed, T) {
        const find = (target) => {
            if (closed) { target = ((target % T) + T) % T; }
            else target = Math.max(0, Math.min(T, target));
            let lo = 0, hi = c.length - 1;
            while (hi - lo > 1) { const m = (lo + hi) >> 1; if (c[m] <= target) lo = m; else hi = m; }
            const seg = c[hi] - c[lo];
            const P = closed ? pts.concat([pts[0]]) : pts;
            return lerp(P[lo], P[Math.min(hi, P.length - 1)], seg > 1e-12 ? (target - c[lo]) / seg : 0);
        };
        const a = find(c[i] - w), b = find(c[i] + w), p = pts[i];
        const u = norm(sub(p, a)), v = norm(sub(b, p));
        if (len(u) < 0.5 || len(v) < 0.5) return 0;
        return Math.acos(Math.max(-1, Math.min(1, dot(u, v)))) * 180 / Math.PI;
    }
    function isSharpNode(n) { // node gốc có tay cầm không thẳng hàng / không có tay cầm
        const a = sub(n.p, n.hin), b = sub(n.hout, n.p);
        if (len(a) < 1e-6 || len(b) < 1e-6) return true;
        return dot(norm(a), norm(b)) < 0.995;
    }

    // ---- xử lý một chuỗi node mở với 2 đầu cố định (a: chỉ số trong mảng, chuỗi nodes[]) ----
    // chain: mảng node (copy), trả về mảng node mới (đầu/cuối là cùng điểm cũ; hout đầu & hin cuối được tính lại)
    function smoothChain(chain, P, o, h, closedLoop, cornerFlags) {
        // cornerFlags[i] = true => node i là góc giữ nguyên (chia chuỗi)
        if (!closedLoop) {
            // chia tại góc
            const pieces = []; let s = 0;
            for (let i = 1; i < chain.length; i++) if (i === chain.length - 1 || cornerFlags[i]) { pieces.push(chain.slice(s, i + 1)); s = i; }
            let res = [];
            pieces.forEach((pc, k) => {
                const r = smoothPiece(pc, P, o, h, false);
                if (k === 0) res = r; else { res[res.length - 1].hout = r[0].hout; res = res.concat(r.slice(1)); }
            });
            return res;
        }
        return smoothPiece(chain, P, o, h, true);
    }
    function smoothPiece(pc, P, o, h, closed) {
        if (!closed && pc.length < 2) return pc;
        const seq = closed ? pc.concat([pc[0]]) : pc;
        const S = sampleOpen(seq, h);
        let pts = S.pts; let nodeArc;
        { const c = cumLen(pts); nodeArc = S.at.map(i => c[i]); }
        if (closed) pts = pts.slice(0, -1);
        const totalLen = cumLen(closed ? pts.concat([pts[0]]) : pts).slice(-1)[0];
        if (totalLen < 1e-9) return pc;
        const hh = Math.max(totalLen / 6000, Math.min(h, P.sigma / 2));
        const N = Math.max(closed ? 8 : 2, Math.round(totalLen / hh));
        const R = resample(pts, N, closed);
        const sigS = P.sigma / (R.T / N);
        const sm = smoothPts(R.pts, sigS, closed);
        const at = arc => { // điểm trên đường đã mượt tại tham số cung (theo đường gốc)
            const x = arc / R.T * N; if (closed) { const i = Math.floor(x) % N, f = x - Math.floor(x); return lerp(sm[i], sm[(i + 1) % N], f); }
            const i = Math.max(0, Math.min(N - 1, Math.floor(x))), f = Math.min(1, x - i); return lerp(sm[i], sm[Math.min(N, i + 1)], f);
        };
        const tanSpan = Math.max(2, Math.round(Math.max(sigS, 2)));
        if (o.reduce) {
            let d = sm, t1 = null, t2 = null;
            if (closed) {
                d = sm.concat([sm[0]]);
                const t = norm(sub(sm[tanSpan % N], sm[(N - tanSpan) % N]));
                t1 = t; t2 = mul(t, -1);
            }
            // nếu không làm mượt tay cầm ở 2 đầu (chế độ chọn điểm) -> dùng tiếp tuyến của đường đã mượt
            const bz = fitOpen(d, P.tol, tanSpan, t1, t2);
            const out = [];
            bz.forEach((b, k) => {
                if (k === 0) out.push({ p: closed ? b[0] : pc[0].p, hin: closed ? b[0] : pc[0].hin, hout: b[1] });
                else out[out.length - 1].hout = b[1];
                out.push({ p: b[3], hin: b[2], hout: b[3] });
            });
            if (closed) { // nối kín: node cuối trùng node đầu
                const last = out.pop(); out[0].hin = last.hin;
                return out;
            }
            out[out.length - 1].p = pc[pc.length - 1].p; out[out.length - 1].hout = pc[pc.length - 1].hout;
            return out;
        }
        // Không giảm điểm: dời node theo đường đã mượt, tay cầm Catmull-Rom (hoặc giữ tay cầm tương đối)
        const m = pc.length;
        const np = pc.map((n, i) => (!closed && (i === 0 || i === m - 1)) ? n.p : at(nodeArc[i]));
        return pc.map((n, i) => {
            const p = np[i];
            if (!o.handles) { const dx = sub(p, n.p); return { p, hin: add(n.hin, dx), hout: add(n.hout, dx) }; }
            const prev = closed ? np[(i - 1 + m) % m] : (i > 0 ? np[i - 1] : null);
            const next = closed ? np[(i + 1) % m] : (i < m - 1 ? np[i + 1] : null);
            let t;
            if (prev && next) t = norm(sub(next, prev));
            else if (next) t = norm(sub(next, p)); else t = norm(sub(p, prev));
            const hin = prev ? sub(p, mul(t, dist(p, prev) / 3)) : n.hin;
            const hout = next ? add(p, mul(t, dist(p, next) / 3)) : n.hout;
            if (!closed && i === 0) return { p, hin: n.hin, hout };
            if (!closed && i === m - 1) return { p, hin, hout: n.hout };
            return { p, hin, hout };
        });
    }

    function cloneNode(n) { return { p: V(n.p.x, n.p.y), hin: V(n.hin.x, n.hin.y), hout: V(n.hout.x, n.hout.y) }; }

    // Phát hiện góc trên toàn subpath (chỉ số node)
    function detectCorners(sp, P, h) {
        const n = sp.nodes.length, flags = new Array(n).fill(false);
        if (n < 3) return flags;
        const seq = sp.closed ? sp.nodes.concat([sp.nodes[0]]) : sp.nodes;
        const S = sampleOpen(seq, h);
        let pts = S.pts; if (sp.closed) pts = pts.slice(0, -1);
        const c = cumLen(sp.closed ? pts.concat([pts[0]]) : pts), T = c[c.length - 1];
        const w = Math.max(P.L * 0.02, h * 3);  // thang đo góc cố định theo kích thước hình (không theo mức smooth)
        const ang = [];
        for (let i = 0; i < n; i++) {
            if ((!sp.closed && (i === 0 || i === n - 1)) || !isSharpNode(sp.nodes[i])) { ang.push(0); continue; }
            const si = S.at[i] % pts.length;
            if (!sp.closed && (c[si] < 2 * w || c[si] > T - 2 * w)) { ang.push(0); continue; } // sát đầu mút: không đo được
            ang.push(Math.min(turnAt(pts, c, si, w, sp.closed, T), turnAt(pts, c, si, w * 2, sp.closed, T)));  // góc thật: vẫn gắt ở thang 2w
        }
        for (let i = 0; i < n; i++) {
            if (ang[i] < 70) continue;
            // cực đại địa phương trong lân cận w
            let ok = true;
            for (let k = 1; k < n; k++) {
                const j = sp.closed ? (i + k) % n : i + k; if (j >= n || j === i) break;
                if (Math.abs(c[S.at[j] % pts.length] - c[S.at[i] % pts.length]) > w) break;
                if (ang[j] > ang[i]) { ok = false; break; }
            }
            for (let k = 1; ok && k < n; k++) {
                const j = sp.closed ? (i - k + n) % n : i - k; if (j < 0 || j === i) break;
                if (Math.abs(c[S.at[j] % pts.length] - c[S.at[i] % pts.length]) > w) break;
                if (ang[j] >= ang[i]) { ok = false; break; }
            }
            flags[i] = ok;
        }
        return flags;
    }

    function smoothSubpath(sp, o) {
        const P = params(o.strength, o.L);
        const n = sp.nodes.length;
        if (n < 2) return sp;
        const h = Math.max(o.L / 3000, Math.min(P.sigma / 2, o.L / 300));
        const corners = o.keepCorners ? detectCorners(sp, P, h) : new Array(n).fill(false);
        const nodes = sp.nodes.map(cloneNode);
        let sel = o.sel ? [...o.sel].filter(i => i >= 0 && i < n) : null;
        if (sel && sel.length >= n) sel = null;
        if (!sel) {
            if (sp.closed) {
                const ci = corners.map((f, i) => f ? i : -1).filter(i => i >= 0);
                if (!ci.length) return { closed: true, nodes: smoothPiece(nodes, P, o, h, true) };
                // xoay để bắt đầu tại 1 góc, xử lý như chuỗi mở rồi đóng lại
                const s = ci[0];
                const rot = nodes.slice(s).concat(nodes.slice(0, s)).concat([nodes[s]]);
                const rf = corners.slice(s).concat(corners.slice(0, s)).concat([true]);
                const r = smoothChain(rot, P, o, h, false, rf);
                const last = r.pop(); r[0].hin = last.hin;
                return { closed: true, nodes: r };
            }
            return { closed: false, nodes: smoothChain(nodes, P, o, h, false, corners) };
        }
        // ---- chỉ các node đang chọn: từng dãy liên tiếp, neo ở node chưa chọn hai bên ----
        const isSel = new Array(n).fill(false); sel.forEach(i => isSel[i] = true);
        const runs = [];
        if (sp.closed) {
            let start = isSel.indexOf(false); // có ít nhất 1 node không chọn
            for (let k = 1; k <= n; k++) {
                const i = (start + k) % n;
                if (isSel[i] && !isSel[(i - 1 + n) % n]) { let j = i; while (isSel[(j + 1) % n]) j = (j + 1) % n; runs.push([(i - 1 + n) % n, (j + 1) % n]); }
            }
        } else {
            for (let i = 0; i < n; i++) if (isSel[i] && (i === 0 || !isSel[i - 1])) {
                let j = i; while (j + 1 < n && isSel[j + 1]) j++;
                runs.push([i === 0 ? 0 : i - 1, j === n - 1 ? n - 1 : j + 1]);
            }
        }
        // thay thế từ cuối về đầu để giữ chỉ số; với path kín dùng mảng xoay
        const repl = []; // {a, b, newChain}
        for (const [a, b] of runs) {
            const idx = []; let i = a; for (;;) { idx.push(i); if (i === b && idx.length > 1) break; i = sp.closed ? (i + 1) % n : i + 1; }
            if (idx.length < 2) continue;
            const chain = idx.map(k => nodes[k]);
            const cf = idx.map((k, q) => q === 0 || q === idx.length - 1 ? true : corners[k]);
            const r = smoothChain(chain, P, o, h, false, cf);
            repl.push({ idx, r });
        }
        // dựng lại danh sách node
        const outMap = new Map(); // chỉ số node đầu dãy -> chuỗi mới (không gồm node cuối)
        const removed = new Set();
        for (const { idx, r } of repl) {
            idx.slice(1, -1).forEach(k => removed.add(k));
            outMap.set(idx[0], { inner: r.slice(1, -1), aHout: r[0].hout, b: idx[idx.length - 1], bHin: r[r.length - 1].hin });
        }
        for (const v of outMap.values()) { nodes[v.b].hin = v.bHin; }
        const out = [];
        for (let i = 0; i < n; i++) {
            if (removed.has(i)) continue;
            const m = outMap.get(i);
            if (m) { nodes[i].hout = m.aHout; out.push(nodes[i]); m.inner.forEach(x => out.push(x)); }
            else out.push(nodes[i]);
        }
        // path kín: dãy chạy vòng qua chỉ số 0 -> các node inner được chèn sau a (đúng thứ tự vòng)
        return { closed: sp.closed, nodes: out };
    }

    function countNodes(sps) { return sps.reduce((s, sp) => s + sp.nodes.length, 0); }
    function bboxOf(sps) {
        let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
        for (const sp of sps) for (const n of sp.nodes) for (const q of [n.p, n.hin, n.hout]) { x0 = Math.min(x0, q.x); y0 = Math.min(y0, q.y); x1 = Math.max(x1, q.x); y1 = Math.max(y1, q.y); }
        return { x0, y0, x1, y1, diag: Math.hypot(x1 - x0, y1 - y0) };
    }
    return { smoothSubpath, countNodes, bboxOf, params, bez };
})();

// ---------------------------------------------------------------- Affinity --
const { Document } = require('/document.js');
const { app } = require('/application.js');
const { Dialog, DialogResult } = require('/dialog.js');
const { Selection } = require('/selections.js');
const { Curve, CurveBuilder, PolyCurve } = require('/geometry.js');
const G = require('affinity:geometry');
const CM = require('/commands.js');
const { UnitType } = require('affinity:common');
let SST = null; try { SST = require('affinity:dom').SubSelectionType; } catch (e) {}

class UserError extends Error {}
const LOG = [];
function log(s) { LOG.push(String(s)); try { console.log('[' + TITLE + '] ' + s); } catch (e) {} }
function alertMsg(msg) { if (globalThis.__SMOOTH_NO_ALERT) { log('ALERT: ' + msg); return; } try { app.alert(msg, TITLE); } catch (e) { log(msg); } }
const ev = x => (x !== null && typeof x === 'object' && 'value' in x) ? x.value : x;
const T_ON = ev(G.CurveNodeType.OnCurve), T_C1 = ev(G.CurveNodeType.Cubic1), T_C2 = ev(G.CurveNodeType.Cubic2);

// ---- đọc / ghi curve ----
function same(a, b, e) { e = e || 1e-9; return Math.abs(a.x - b.x) < e && Math.abs(a.y - b.y) < e; }
function curveToSub(cv) {
    const ns = cv.nodes, out = []; let pendingHin = null, firstHinLater = null;
    for (const nd of ns) {
        const t = ev(nd.type), p = { x: nd.position.x, y: nd.position.y };
        if (t === T_ON) { out.push({ p, hin: pendingHin || p, hout: p, style: ev(nd.style) }); pendingHin = null; }
        else if (t === T_C1) { if (out.length) out[out.length - 1].hout = p; }
        else if (t === T_C2) { pendingHin = p; }
    }
    const closed = !!cv.isClosed;
    if (closed && pendingHin && out.length) out[0].hin = pendingHin;
    // CurveBuilder.close() có thể để lại node cuối trùng node đầu -> gộp lại
    if (closed && out.length > 2 && same(out[out.length - 1].p, out[0].p, 1e-6)) { const last = out.pop(); if (!same(last.hin, last.p)) out[0].hin = last.hin; }
    return { closed, nodes: out };
}
function onCurveIndexMap(cv) {      // chỉ số điểm (point index) -> thứ tự node on-curve
    const m = new Map(); let k = 0;
    cv.nodes.forEach((nd, i) => { if (ev(nd.type) === T_ON) m.set(i, k++); });
    return m;
}
function buildCurveBuilder(sp) {
    const b = CurveBuilder.create(); const n = sp.nodes;
    b.begin(n[0].p);
    const seg = (a, c) => { if (same(a.hout, a.p) && same(c.hin, c.p)) b.lineTo(c.p); else b.addBezier(a.hout, c.hin, c.p); };
    for (let i = 0; i + 1 < n.length; i++) seg(n[i], n[i + 1]);
    if (sp.closed) { seg(n[n.length - 1], n[0]); b.close(); }
    return b.createCurve();
}
function buildCurveNodes(sp) {      // cách 2: append CurveNode trực tiếp
    const cv = Curve.create(); const n = sp.nodes;
    const mk = (pos, type, style) => { const c = new G.CurveNode(); c.position = pos; c.type = type; c.style = style; return c; };
    const SMOOTH = G.CurveNodeStyle.Smooth, CUSP = G.CurveNodeStyle.Cusp;
    const styleOf = nd => (same(nd.hin, nd.p) || same(nd.hout, nd.p)) ? CUSP : (Math.abs((nd.p.x - nd.hin.x) * (nd.hout.y - nd.p.y) - (nd.p.y - nd.hin.y) * (nd.hout.x - nd.p.x)) < 1e-6 * (1 + Math.hypot(nd.hout.x - nd.hin.x, nd.hout.y - nd.hin.y) ** 2) ? SMOOTH : CUSP);
    const segs = n.length - 1 + (sp.closed ? 1 : 0);
    for (let i = 0; i < n.length; i++) {
        cv.appendNode(mk(n[i].p, G.CurveNodeType.OnCurve, styleOf(n[i])));
        if (i < segs) { const nx = n[(i + 1) % n.length]; cv.appendNode(mk(n[i].hout, G.CurveNodeType.Cubic1, CUSP)); cv.appendNode(mk(nx.hin, G.CurveNodeType.Cubic2, CUSP)); }
    }
    if (sp.closed) cv.makeClosed();
    return cv;
}
function rawOnCount(cv) { return cv.nodes.filter(nd => ev(nd.type) === T_ON).length; }
function checkCurve(cv, sp) {
    try { const r = curveToSub(cv); return r.closed === sp.closed && r.nodes.length === sp.nodes.length; } catch (e) { return false; }
}
function subToCurve(sp) {
    let cv = null;
    try { const c2 = buildCurveNodes(sp); if (checkCurve(c2, sp)) return c2; if (!subToCurve.warned) log('appendNode: số node không khớp'); subToCurve.warned = 1; } catch (e) { if (!subToCurve.warned) log('appendNode lỗi: ' + e.message); subToCurve.warned = 1; }
    try { cv = buildCurveBuilder(sp); if (checkCurve(cv, sp)) return cv; } catch (e) { log('CurveBuilder lỗi: ' + e.message); }
    if (cv) return cv;   // vẫn dùng kết quả CurveBuilder (hình đúng, chỉ khác số node)
    throw new Error('Không dựng được curve');
}
function setCurves(doc, node, poly) {
    const ci = node.curvesInterface; const tries = [];
    const DC = CM.DocumentCommand;
    if (DC && typeof DC.createSetCurves === 'function') {
        tries.push(['DocumentCommand.createSetCurves(ci,pc)', () => DC.createSetCurves(ci, poly)]);
        tries.push(['DocumentCommand.createSetCurves(h,h)', () => DC.createSetCurves(ci.handle, poly.handle)]);
    }
    tries.push(['DocumentCommandApi.createSetCurvesCommand', () => {
        const { DocumentCommandApi } = require('affinity:commands');
        const h = DocumentCommandApi.createSetCurvesCommand(ci.handle, poly.handle);
        return new DC(h);
    }]);
    let last = null;
    for (const [nm, mk] of tries) {
        try { const cmd = mk(); if (!cmd) continue; doc.executeCommand(cmd); log('ghi curve bằng ' + nm); return; }
        catch (e) { last = e; log(nm + ' lỗi: ' + e.message); }
    }
    throw new Error('Không ghi được đường cong mới (' + (last && last.message) + ')');
}

// ---- lựa chọn & node đang chọn ----
function collectVectorNodes(nodes, out) {
    for (const n of nodes) {
        if (n.isPolyCurveNode || n.isShapeNode) out.push(n);
        else if ((n.isGroupNode || n.isContainerNode) && !n.isTextNode) { try { collectVectorNodes(n.children, out); } catch (e) {} }
    }
    return out;
}
function nodeSubSel(item) {        // -> Map(curveID -> [nodeID...]) hoặc null
    let ss = null;
    try { if (SST && SST.CurveNode) ss = item.getSubSelectionOfType(SST.CurveNode); } catch (e) {}
    if (!ss) { try { for (const s of item.subSelections) if (String(s[Symbol.toStringTag]) === 'CurveNodeSubSelection') { ss = s; break; } } catch (e) {} }
    if (!ss) return null;
    const m = new Map();
    let items = []; try { items = ss.items; } catch (e) {}
    for (const it of items) {
        const c = ev(it.curveID ?? it.curveId ?? it.curve ?? 0);
        const ids = [];
        if (it.nodeID !== undefined || it.nodeId !== undefined) ids.push(ev(it.nodeID ?? it.nodeId));
        else if (it.first !== undefined && it.last !== undefined) for (let k = ev(it.first); k <= ev(it.last); k++) ids.push(k);
        else if (it.begin !== undefined && it.end !== undefined) for (let k = ev(it.begin); k < ev(it.end); k++) ids.push(k);
        if (!m.has(c)) m.set(c, []);
        m.get(c).push(...ids);
    }
    return m.size ? m : null;
}
function readSelection(doc) {
    const sel = doc.selection; const targets = []; let selPts = 0;
    for (const item of sel.items) {
        const n = item.node; if (!n) continue;
        const nodes = collectVectorNodes([n], []);
        let sub = null; try { sub = nodeSubSel(item); } catch (e) {}
        if (sub) for (const v of sub.values()) selPts += v.length;
        nodes.forEach(x => targets.push({ node: x, sub: x === n ? sub : null }));
    }
    return { targets, selPts };
}
// nodeID = chỉ số điểm trong Curve.nodes (gồm cả tay cầm; đã kiểm tra trên Affinity 3.3.1) -> đổi về thứ tự node on-curve.
// Node trùng ở cuối đường kín (= node đầu) quy về 0; id trỏ vào tay cầm thì bỏ qua.
function toOrdinals(cv, ids, nOn) {
    const m = onCurveIndexMap(cv); const out = new Set();
    for (const i of ids) if (m.has(i)) out.add(m.get(i) % nOn);
    return out;
}

// ---- dialog: chỉ đọc thiết lập, KHÔNG sửa tài liệu trong handler ----
const PREF_KEY = '__smoothPanelPrefs';
function showDialog(info) {
    const pr = Object.assign({ strength: 40, scope: info.selPts ? 1 : 0, reduce: true, handles: true, corners: true, overwrite: false }, globalThis[PREF_KEY] || {});
    const dlg = Dialog.create(TITLE);
    const col = dlg.addColumn();
    const g0 = col.addGroup('');
    g0.addStaticText('Đang chọn', info.targets.length + ' đường/hình' + (info.selPts ? ' · ' + info.selPts + ' điểm (Node Tool)' : ''));
    const g1 = col.addGroup('Mức smooth');
    let sl;
    try { sl = g1.addUnitValueEditor('Mức smooth (0–100)', UnitType.Number, UnitType.Number, pr.strength, 0, 100); try { sl.setPrecision(0); } catch (e) {} try { sl.setShowPopupSlider(true); } catch (e) {} }
    catch (e) { log('UnitValueEditor lỗi, dùng ComboBox: ' + e.message); sl = null; }
    const PRE = [5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100];
    const slCombo = sl ? null : g1.addComboBox('Mức smooth', PRE.map(String), Math.max(0, PRE.indexOf(pr.strength)));
    const g2 = col.addGroup('Phạm vi');
    const scope = g2.addRadioGroup ? g2.addRadioGroup('', ['Toàn bộ hình', 'Chỉ các điểm đang chọn'], pr.scope) : g2.addComboBox('', ['Toàn bộ hình', 'Chỉ các điểm đang chọn'], pr.scope);
    const g3 = col.addGroup('Tuỳ chọn');
    const cReduce = g3.addCheckBox('Giảm bớt điểm', pr.reduce);
    const cHandles = g3.addCheckBox('Làm mượt tay cầm', pr.handles);
    const cCorners = g3.addCheckBox('Giữ góc nhọn', pr.corners);
    const cOver = g3.addCheckBox('Ghi đè lên hình gốc', pr.overwrite);
    const g4 = col.addGroup('');
    g4.addStaticText('', 'Mặc định: tạo bản sao "(smooth N)" và ẩn bản gốc. Chưa ưng → Ctrl+Z rồi chạy lại.');
    const res = dlg.runModal();
    const ok = res === DialogResult.Ok || (res && ev(res)) === ev(DialogResult.Ok);
    if (!ok) return null;
    let strength = sl ? Number(ev(sl.value)) : PRE[slCombo.selectedIndex || 0];
    if (!isFinite(strength)) strength = pr.strength;
    const o = { strength: Math.round(Math.max(0, Math.min(100, strength))), scope: scope.selectedIndex || 0,
        reduce: !!cReduce.value, handles: !!cHandles.value, corners: !!cCorners.value, overwrite: !!cOver.value };
    globalThis[PREF_KEY] = o;
    return o;
}

// ---- xử lý 1 node (sau khi dialog đã đóng) ----
function processNode(doc, t, o, stats) {
    const orig = t.node;
    let name = ''; try { name = orig.userDescription || ''; } catch (e) {}
    if (!name) { try { name = orig.isShapeNode ? 'Shape' : 'Curve'; } catch (e) { name = 'Curve'; } }
    let target = orig, copy = null;
    if (!o.overwrite) target = copy = orig.duplicate();
    const st = { cur: target };
    try { return processTarget(doc, t, o, stats, orig, target, name, st); }
    catch (e) { if (copy) { try { doc.deleteSelection(Selection.create(doc, st.cur)); } catch (e2) { log('xoá bản sao lỗi: ' + e2.message); } } throw e; }
}
function processTarget(doc, t, o, stats, orig, target, name, st) {
    if (target.isShapeNode) {
        // Convert to Curves: chọn đúng node đó rồi đọc lại selection (newNodes của lệnh này trả về rỗng)
        doc.selection = Selection.create(doc, target);
        const cmd = CM.DocumentCommand.createConvertToCurves(Selection.create(doc, target));
        doc.executeCommand(cmd);
        let nn = null; try { nn = cmd.newNodes && cmd.newNodes[0]; } catch (e) {}
        if (!nn || !nn.isPolyCurveNode) { const s = Array.from(doc.selection.nodes || []); nn = s.find(x => x.isPolyCurveNode); }
        if (!nn || !nn.isPolyCurveNode) throw new Error('Không chuyển được Shape sang Curves');
        target = nn; st.cur = nn;
    }
    const poly = target.polyCurve;
    const cvs = []; for (let i = 0; i < poly.curveCount; i++) cvs.push(poly.at(i));
    const subs = cvs.map(curveToSub);
    const L = SM.bboxOf(subs).diag || 1;
    const out = PolyCurve.create(); let n0 = 0, n1 = 0;
    subs.forEach((sp, i) => {
        let sel = null;
        if (o.scope === 1) {
            const ids = t.sub ? (t.sub.get(i) || []) : [];
            sel = toOrdinals(cvs[i], ids, sp.nodes.length);
        }
        let r = sp;
        if (sp.nodes.length >= 2 && (o.scope === 0 || sel.size)) r = SM.smoothSubpath(sp, { strength: o.strength, reduce: o.reduce, handles: o.handles, keepCorners: o.corners, L, sel: o.scope === 1 ? sel : null });
        n0 += sp.nodes.length; n1 += r.nodes.length;
        out.addCurve(r === sp ? cvs[i] : subToCurve(r));
    });
    setCurves(doc, target, out);
    let n2 = -1; try { const p2 = target.polyCurve; n2 = 0; for (let i = 0; i < p2.curveCount; i++) n2 += curveToSub(p2.at(i)).nodes.length; } catch (e) {}
    if (!o.overwrite) {
        try { target.userDescription = name + ' (smooth ' + o.strength + ')'; } catch (e) { log('đặt tên lỗi: ' + e.message); }
        try { doc.setVisible(false, Selection.create(doc, orig)); } catch (e) { log('ẩn bản gốc lỗi: ' + e.message); }
    }
    stats.push({ name, n0, n1, n2, subpaths: subs.length });
    return target;
}

function main() {
    const doc = globalThis.__SMOOTH_DOC || Document.current;   // __SMOOTH_DOC: chỉ dùng cho test tự động
    if (!doc) throw new UserError('Chưa mở tài liệu nào.');
    const info = readSelection(doc);
    if (!info.targets.length) throw new UserError('Hãy chọn ít nhất một đường vẽ (Curve) hoặc Shape rồi chạy lại.\n(Text, ảnh, pixel layer không áp dụng.)');
    const o = globalThis.__SMOOTH_OPTS ? Object.assign({ strength: 40, scope: 0, reduce: true, handles: true, corners: true, overwrite: false }, globalThis.__SMOOTH_OPTS) : showDialog(info);
    if (!o) return;
    if (o.scope === 1 && !info.selPts)
        throw new UserError('Phạm vi "Chỉ các điểm đang chọn" cần chọn vài node bằng Node Tool (A) trước khi chạy script.\nKhông thấy node nào đang chọn — hãy chọn node rồi chạy lại, hoặc dùng "Toàn bộ hình".');
    const results = [], stats = [], errs = [];
    for (const t of info.targets) {
        if (o.scope === 1 && !t.sub) continue;
        try { results.push(processNode(doc, t, o, stats)); }
        catch (e) { errs.push(e.message); log('lỗi: ' + (e.stack || e.message)); }
    }
    try { if (results.length) doc.selection = Selection.create(doc, results); } catch (e) {}
    globalThis.__SMOOTH_LAST = { stats, errs, log: LOG.slice() };
    const sum = stats.map(s => '• ' + s.name + ': ' + s.n0 + ' → ' + (s.n2 >= 0 ? s.n2 : s.n1) + ' điểm').join('\n');
    if (errs.length) alertMsg('Xong ' + results.length + ' hình, lỗi ' + errs.length + ':\n' + errs.join('\n'));
    else if (globalThis.__SMOOTH_NO_ALERT) log(sum);
    // thành công: không bật thông báo cho đỡ phiền (thông tin xem trong console)
    else log(sum);
}

try { main(); }
catch (e) { if (e instanceof UserError) alertMsg(e.message); else { log(e.stack || e.message); alertMsg('Lỗi: ' + e.message); } }
})();
