#!/usr/bin/env python3
"""Review crawler candidates before anything is published.

Nothing here touches GitHub. Approving copies the photo into docs/images and
adds it to the live catalog; publishing is a separate, explicit step (publish.py).

Local web UI (recommended):      python3 review.py            -> http://127.0.0.1:8767/
List pending:                    python3 review.py --list
Approve / reject from terminal:  python3 review.py --approve <id> --tier tree
                                 python3 review.py --reject  <id>

The UI binds to 127.0.0.1 only, so it is not reachable from the LAN.
"""
import argparse, html, json, mimetypes, os, re, shutil, sys, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
from PIL import Image

LOCK = threading.Lock()
TIERS = ("portrait", "kitten", "tree", "sleep", "play")
TIER_LABEL = {"portrait": "Portrait", "kitten": "Kitten", "tree": "In a tree / climbing",
              "sleep": "Sleeping / loafing", "play": "Play / hunt"}


def next_number(cat):
    nums = [int(m.group(1)) for m in
            (re.match(r"(\d+)_", os.path.basename(c.get("file", ""))) for c in cat) if m]
    return (max(nums) + 1) if nums else 1


def approve(pid, tier=None):
    with LOCK:
        pending = C.load_json(C.PENDING, [])
        item = next((p for p in pending if p["id"] == pid), None)
        if not item:
            return False, "not found in pending queue"
        tier = tier if tier in TIERS else item.get("tier", "portrait")
        src = os.path.join(C.ROOT, item["file"])
        if not os.path.exists(src):
            return False, "staged file missing: " + item["file"]

        cat = C.load_catalog()
        if any(c["id"] == pid for c in cat):
            return False, "already in catalog"

        n = next_number(cat)
        slug = C.slugify(item.get("title") or "cat")
        name = f"{n:02d}_{tier}_{slug}.jpg"
        dest = os.path.join(C.DIST, "images", name)
        os.makedirs(os.path.dirname(dest), exist_ok=True)

        im = Image.open(src)
        im.load()
        im = im.convert("RGB")
        im.thumbnail((1400, 1400), Image.LANCZOS)
        im.save(dest, "JPEG", quality=88, optimize=True)

        entry = dict(item)
        entry.update(id=pid, file="images/" + name, tier=tier,
                     license_url=item.get("license_url") or C.license_url(item.get("license", "")),
                     w=im.size[0], h=im.size[1], added_at=date.today().isoformat(),
                     flags=[f for f in (item.get("flags") or []) if f != "awaiting review"])
        entry.pop("url", None)
        entry.pop("dh", None)
        cat.append(entry)
        C.save_catalog(cat)
        C.write_derived()

        pending = [p for p in pending if p["id"] != pid]
        C.save_json(C.PENDING, pending)
        try:
            os.remove(src)
        except OSError:
            pass
        return True, f"approved as images/{name}"


def reject(pid):
    with LOCK:
        pending = C.load_json(C.PENDING, [])
        item = next((p for p in pending if p["id"] == pid), None)
        if not item:
            return False, "not found in pending queue"
        src = os.path.join(C.ROOT, item["file"])
        os.makedirs(C.REJECTED, exist_ok=True)
        if os.path.exists(src):
            shutil.move(src, os.path.join(C.REJECTED, os.path.basename(src)))
        state = C.load_json(C.STATE, {"seen": [], "rejected": []})
        if pid not in state["rejected"]:
            state["rejected"].append(pid)
        C.save_json(C.STATE, state)
        pending = [p for p in pending if p["id"] != pid]
        C.save_json(C.PENDING, pending)
        return True, "rejected"


# ----------------------------------------------------------------- web UI
PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Review queue — domestic cat crawler</title>
<style>
 :root{--bg:#0b0f14;--panel:#131a22;--line:#243040;--text:#e6edf3;--muted:#93a1b1;
       --accent:#35d0ba;--ok:#3fb950;--no:#ff6b81;--warn:#f0883e}
 *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--text);
   font:15px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;
   padding:26px clamp(14px,4vw,40px) 60px}
 header,main{max-width:1300px;margin:0 auto}
 h1{font-size:24px;margin:0 0 4px} .sub{color:var(--muted);margin:0 0 14px}
 .banner{border:1px solid var(--line);background:#101820;border-radius:10px;
   padding:10px 14px;color:#b8c4d0;font-size:13.5px;margin:0 0 18px}
 .banner b{color:#e6edf3}
 .grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fill,minmax(330px,1fr))}
 article{background:var(--panel);border:1px solid var(--line);border-radius:12px;overflow:hidden;
   display:flex;flex-direction:column}
 .imgwrap{background:#070a0e;aspect-ratio:4/3;display:flex;align-items:center;justify-content:center}
 .imgwrap img{max-width:100%;max-height:100%;object-fit:contain;display:block;cursor:zoom-in}
 .body{padding:12px 14px 14px;display:flex;flex-direction:column;gap:8px}
 .title{font-weight:600;font-size:14.5px;line-height:1.3}
 .cap{color:#c2cedb;font-size:13px;white-space:pre-wrap;max-height:5.6em;overflow:auto}
 .meta{font-size:12.5px;color:var(--muted)}
 .meta a{color:var(--accent);text-decoration:none}
 .flags{display:flex;flex-wrap:wrap;gap:6px}
 .flag{font-size:11.5px;color:#ffcf9e;background:#f0883e1f;border:1px solid #f0883e55;
   border-radius:6px;padding:2px 7px}
 .row{display:flex;gap:8px;align-items:center;margin-top:2px}
 select{background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:8px;
   padding:7px 9px;font:inherit;font-size:13px;flex:1;min-width:0}
 button{border:1px solid var(--line);border-radius:8px;font:inherit;font-size:13.5px;
   padding:8px 12px;cursor:pointer;background:#1a232e;color:var(--text)}
 button.ok{background:#17331f;border-color:#2c6a3b;color:#b8f0c6;font-weight:600}
 button.no{background:#331a20;border-color:#6a2c39;color:#ffc2cc;font-weight:600}
 button:disabled{opacity:.45;cursor:default}
 .empty{padding:28px;border:1px dashed var(--line);border-radius:12px;color:var(--muted);
   text-align:center} .empty a{color:var(--accent)}
 .toast{position:fixed;bottom:18px;left:50%;transform:translateX(-50%);background:#16202b;
   border:1px solid var(--line);color:var(--text);padding:10px 16px;border-radius:10px;
   font-size:13.5px;opacity:0;pointer-events:none;transition:.2s}
 .toast.on{opacity:1}
 .done{text-align:center;padding:36px;border:1px solid var(--line);border-radius:12px;
   background:#101820} .done h2{margin:0 0 6px;color:var(--ok)}
 code{background:#0a0e13;border:1px solid var(--line);padding:1px 5px;border-radius:5px;font-size:12.5px}
</style></head><body>
<header>
 <h1>Review queue</h1>
 <p class="sub"><span id="n">__N__</span> candidate(s) waiting · nothing here is public or pushed</p>
 <div class="banner"><b>Approve</b> copies a photo into <code>docs/images/</code> and adds it to the
 live catalog. <b>Reject</b> moves it to <code>crawler/rejected/</code>. GitHub is only updated when
 you run <code>python3 publish.py</code> — review is local to this machine (127.0.0.1).</div>
</header>
<main>
 <div class="grid" id="grid"></div>
 <div id="empty" hidden class="empty">Queue is empty. Run <code>python3 crawler/crawl.py</code>
   to look for new photos, or <code>python3 publish.py</code> to push approved ones.</div>
</main>
<div class="toast" id="toast"></div>
<script>
const TIERS = {portrait:"Portrait", kitten:"Kitten", tree:"In a tree / climbing", sleep:"Sleeping / loafing", play:"Play / hunt"};
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let pending = __PENDING__;

function card(p){
  const el = document.createElement("article");
  el.dataset.id = p.id;
  const flags = (p.flags||[]).filter(f=>f!=="awaiting review");
  el.innerHTML = `
    <div class="imgwrap"><a href="/img/${encodeURIComponent(p.file.split("/").pop())}" target="_blank">
      <img loading="lazy" src="/img/${encodeURIComponent(p.file.split("/").pop())}" alt=""></a></div>
    <div class="body">
      <div class="title">${esc(p.title||"Untitled")}</div>
      <div class="cap">${esc(p.caption||"")}</div>
      <div class="meta">${esc(p.credit||"unknown")} · ${esc(p.license||"see source")} · ${esc(p.source||"")}
        ${p.page ? ` · <a href="${esc(p.page)}" target="_blank" rel="noopener">source ↗</a>` : ""}</div>
      <div class="flags">${flags.map(f=>`<span class="flag">${esc(f)}</span>`).join("")}</div>
      <div class="row">
        <select aria-label="Category">
          ${Object.entries(TIERS).map(([k,v])=>`<option value="${k}" ${p.tier===k?"selected":""}>${v}</option>`).join("")}
        </select>
      </div>
      <div class="row">
        <button class="ok">Approve</button>
        <button class="no">Reject</button>
      </div>
    </div>`;
  const sel = el.querySelector("select");
  const [ok, no] = el.querySelectorAll("button");
  async function decide(action){
    ok.disabled = no.disabled = sel.disabled = true;
    try{
      const r = await fetch("/api/decide", {method:"POST", headers:{"Content-Type":"application/json"},
        body: JSON.stringify({id:p.id, action, tier:sel.value})});
      const j = await r.json();
      if(!j.ok) throw new Error(j.error||"failed");
      el.remove(); pending = pending.filter(x=>x.id!==p.id);
      document.getElementById("n").textContent = pending.length;
      toast(j.message||action);
      if(!pending.length){ document.getElementById("empty").hidden=false; }
    }catch(e){ toast("Error: "+e.message); ok.disabled=no.disabled=sel.disabled=false; }
  }
  ok.onclick = ()=>decide("approve");
  no.onclick = ()=>decide("reject");
  return el;
}
function toast(m){ const t=document.getElementById("toast"); t.textContent=m; t.classList.add("on");
  clearTimeout(t._h); t._h=setTimeout(()=>t.classList.remove("on"),2600); }
const grid = document.getElementById("grid");
pending.forEach(p=>grid.append(card(p)));
document.getElementById("empty").hidden = pending.length>0;
</script></body></html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            pending = C.load_json(C.PENDING, [])
            body = (PAGE.replace("__N__", str(len(pending)))
                        .replace("__PENDING__", json.dumps(pending, ensure_ascii=False)))
            self._send(200, body, "text/html; charset=utf-8")
        elif path == "/api/pending":
            self._send(200, json.dumps(C.load_json(C.PENDING, [])))
        elif path.startswith("/img/"):
            name = os.path.basename(urllib.parse.unquote(path[5:]))
            f = os.path.join(C.INBOX, name)
            if not os.path.exists(f):
                self._send(404, '{"error":"missing"}')
                return
            ctype = mimetypes.guess_type(f)[0] or "application/octet-stream"
            with open(f, "rb") as fh:
                self._send(200, fh.read(), ctype)
        else:
            self._send(404, '{"error":"not found"}')

    def do_POST(self):
        origin = self.headers.get("Origin")
        if origin and origin not in ("http://127.0.0.1:%d" % self.server.server_port,
                                     "http://localhost:%d" % self.server.server_port):
            self._send(403, '{"error":"bad origin"}')
            return
        if urllib.parse.urlparse(self.path).path != "/api/decide":
            self._send(404, '{"error":"not found"}')
            return
        try:
            n = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(n) or b"{}")
            pid, action = data.get("id"), data.get("action")
            if action == "approve":
                ok, msg = approve(pid, data.get("tier"))
            elif action == "reject":
                ok, msg = reject(pid)
            else:
                ok, msg = False, "unknown action"
            remaining = len(C.load_json(C.PENDING, []))
            self._send(200 if ok else 400,
                       json.dumps({"ok": ok, "message": msg, "remaining": remaining}))
        except Exception as e:
            self._send(400, json.dumps({"ok": False, "error": str(e)}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--approve", metavar="ID")
    ap.add_argument("--reject", metavar="ID")
    ap.add_argument("--tier", choices=TIERS)
    args = ap.parse_args()
    C.ensure_dirs()

    if args.list:
        pending = C.load_json(C.PENDING, [])
        print(f"{len(pending)} pending")
        for p in pending:
            print(f"  {p['id']}  [{p.get('tier')}]  {p.get('title','')[:60]}")
        return
    if args.approve:
        ok, msg = approve(args.approve, args.tier)
        print(("OK " if ok else "FAIL ") + msg)
        sys.exit(0 if ok else 1)
    if args.reject:
        ok, msg = reject(args.reject)
        print(("OK " if ok else "FAIL ") + msg)
        sys.exit(0 if ok else 1)

    pending = C.load_json(C.PENDING, [])
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Review queue: http://127.0.0.1:{args.port}/   ({len(pending)} pending)")
    print("Local only. Approve/reject in the browser; publish with python3 publish.py")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
