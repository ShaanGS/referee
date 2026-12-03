"""Self-contained HTML evidence reports (inline SVG and fonts, no network, no JS libraries).

A report is written into the evidence directory *before* it is signed, so it is
covered by the manifest like every other file. It only displays what Referee
measured; the verdict comes from verdict.json, never from the page.

Design rules (docs/design.md): monochrome, colour only for a verdict (green pass,
red fail, amber tamper); Geist for words and numbers, Geist Mono only for code,
paths and ids; hairlines and one surface step for depth.
"""
from __future__ import annotations

import base64
import csv
import html
import json
import math
import re
from datetime import datetime
from pathlib import Path

E = html.escape
FONTS = Path(__file__).with_name("assets") / "fonts"


def _font_face() -> str:
    out = []
    for fam, f in (("Geist", "Geist.woff2"), ("Geist Mono", "GeistMono.woff2")):
        p = FONTS / f
        if p.exists():
            b = base64.b64encode(p.read_bytes()).decode()
            out.append(f"@font-face{{font-family:'{fam}';font-weight:100 900;font-display:block;"
                       f"src:url(data:font/woff2;base64,{b}) format('woff2')}}")
    return "".join(out)


CSS = """
:root{color-scheme:dark;--bg:#0a0a0b;--surface:#111113;--raised:#17171a;--well:#0d0d0f;
--line:rgba(255,255,255,.08);--line2:rgba(255,255,255,.13);--grid:rgba(255,255,255,.055);
--ink:#ededef;--ink2:#a1a1a8;--ink3:#6e6e76;--ink4:#4a4a50;
--pass:#45c97f;--pass-t:rgba(69,201,127,.12);--fail:#ff6b6b;--fail-t:rgba(255,107,107,.12);
--tamper:#f5b544;--tamper-t:rgba(245,181,68,.12);--neutral-t:rgba(255,255,255,.07);
--add:rgba(69,201,127,.12);--del:rgba(255,107,107,.12);--hatch:rgba(255,255,255,.07);
--shadow:0 0 0 1px var(--line)}
@media (prefers-color-scheme:light){:root:where(:not([data-theme="dark"])){color-scheme:light;--bg:#fafafa;
--surface:#ffffff;--raised:#ffffff;--well:#f5f5f6;--line:rgba(0,0,0,.08);--line2:rgba(0,0,0,.14);
--grid:rgba(0,0,0,.06);--ink:#17171a;--ink2:#5c5c66;--ink3:#7c7c86;--ink4:#b4b4bb;
--pass:#16834a;--pass-t:rgba(22,131,74,.09);--fail:#d4342c;--fail-t:rgba(212,52,44,.08);
--tamper:#a35f00;--tamper-t:rgba(163,95,0,.09);--neutral-t:rgba(0,0,0,.05);
--add:rgba(22,131,74,.09);--del:rgba(212,52,44,.08);--hatch:rgba(0,0,0,.06);
--shadow:0 0 0 1px var(--line),0 1px 2px rgba(0,0,0,.04)}}
*{box-sizing:border-box}html{background:var(--bg)}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/20px "Geist",ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
letter-spacing:-.006em;-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums}
code,pre,.mono{font-family:"Geist Mono",ui-monospace,"SF Mono","Cascadia Mono",Consolas,monospace;font-size:12.5px;letter-spacing:0}
a{color:var(--ink);text-decoration:underline;text-decoration-color:var(--line2);text-underline-offset:3px}
a:hover{text-decoration-color:var(--ink2)}
svg.i{width:16px;height:16px;flex:none;stroke:currentColor;fill:none;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round}
.nav{height:52px;display:flex;align-items:center;gap:10px;padding:0 24px;border-bottom:1px solid var(--line);
background:var(--bg);position:sticky;top:0;z-index:5}
.brand{display:flex;margin-right:6px;align-items:center;gap:9px;font-weight:600;letter-spacing:-.02em;font-size:15px;color:var(--ink)}
.brand svg{width:20px;height:20px}
.sl{color:var(--ink4);font-size:18px;font-weight:300;margin:0 10px 0 2px}
.crumb{color:var(--ink2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.crumb.cur{color:var(--ink)}.sp{flex:1}
.chip{display:inline-flex;align-items:center;gap:6px;height:26px;padding:0 10px;border-radius:999px;font-size:12.5px;
color:var(--ink2);box-shadow:inset 0 0 0 1px var(--line);white-space:nowrap}
.chip svg.i{width:14px;height:14px}.chip.ok{color:var(--pass)}
main{max-width:960px;margin:0 auto;padding:40px 24px 64px}
.eyebrow{display:flex;align-items:center;gap:10px;color:var(--ink2);font-size:13px;margin-bottom:14px}
h1{font-size:30px;line-height:36px;letter-spacing:-.025em;font-weight:600;margin:0}
.lede{font-size:15px;line-height:22px;color:var(--ink2);margin:8px 0 0;max-width:720px}
.meta{display:flex;flex-wrap:wrap;gap:6px 16px;margin:18px 0 0;color:var(--ink3);font-size:13px}
.meta span{display:inline-flex;align-items:center;gap:6px}.meta svg.i{width:14px;height:14px}
.badge{display:inline-flex;align-items:center;gap:6px;height:22px;padding:0 8px;border-radius:6px;font-size:12px;
font-weight:600;letter-spacing:.02em;color:var(--c);background:var(--t)}
.badge:before{content:"";width:6px;height:6px;border-radius:50%;background:currentColor}
.PASS{--c:var(--pass);--t:var(--pass-t)}.FAIL{--c:var(--fail);--t:var(--fail-t)}
.TAMPER{--c:var(--tamper);--t:var(--tamper-t)}.INCONCLUSIVE{--c:var(--ink2);--t:var(--neutral-t)}
h2{font-size:16px;line-height:22px;font-weight:600;letter-spacing:-.011em;margin:44px 0 12px;display:flex;align-items:baseline;gap:10px}
h2 small{font-size:13px;font-weight:400;color:var(--ink3);letter-spacing:0}
.card{background:var(--surface);border-radius:12px;box-shadow:var(--shadow);overflow:hidden}
.card+.card{margin-top:12px}
.rows .row{display:grid;grid-template-columns:20px 168px minmax(0,1fr) auto;gap:14px;align-items:start;padding:13px 18px;
border-top:1px solid var(--line)}
.rows .row:first-child{border-top:0}
.row .ic{margin-top:2px}.row .ic.ok{color:var(--pass)}.row .ic.bad{color:var(--fail)}.row .ic.warn{color:var(--tamper)}
.row .n{font-weight:500}.row .v{color:var(--ink)}.row .lim{color:var(--ink3);font-size:13px;text-align:right;white-space:nowrap}
.row .d{grid-column:3/5;color:var(--ink2);font-size:13px;line-height:19px;margin-top:-6px}
.row.bad .v{color:var(--fail)}
.ch{display:flex;align-items:baseline;gap:12px;padding:16px 18px 0;flex-wrap:wrap}
.ch h3{font-size:14px;font-weight:600;margin:0}.ch p{margin:0;color:var(--ink3);font-size:13px;flex:1 1 300px}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-top:1px solid var(--line)}
.stat{padding:14px 18px;border-left:1px solid var(--line)}.stat:first-child{border-left:0}
.stat .k{color:var(--ink3);font-size:12.5px}.stat .v{font-size:22px;line-height:28px;font-weight:600;letter-spacing:-.02em;margin-top:2px}
.stat .v small{font-size:13px;font-weight:400;color:var(--ink3);letter-spacing:0;margin-left:3px}
.stat.bad .v{color:var(--fail)}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:12.5px;color:var(--ink3);padding:10px 18px 0}
.legend i{display:inline-block;width:12px;height:2px;vertical-align:3px;margin-right:6px;background:var(--ink2)}
.legend i.dash{background:repeating-linear-gradient(90deg,var(--ink3) 0 4px,transparent 4px 7px)}
.legend i.dot{width:7px;height:7px;border-radius:50%;vertical-align:0;background:var(--fail)}
.legend i.box{width:10px;height:10px;border-radius:2px;vertical-align:-1px;background:var(--hatch);box-shadow:inset 0 0 0 1px var(--line2)}
.plot{padding:6px 10px 12px}
svg.chart{display:block;width:100%;height:auto}svg.chart text{fill:var(--ink3);font-size:11px;font-family:inherit}
.kv{display:grid;grid-template-columns:repeat(2,1fr)}
.kv div{padding:12px 18px;border-top:1px solid var(--line);display:flex;justify-content:space-between;gap:16px}
.kv div:nth-child(odd){border-right:1px solid var(--line)}.kv div:nth-child(-n+2){border-top:0}
.kv span{color:var(--ink3)}.kv b{font-weight:500;text-align:right}
.seal{display:flex;gap:14px;align-items:flex-start;padding:16px 18px}
.seal .ic{width:32px;height:32px;border-radius:8px;display:grid;place-items:center;color:var(--pass);background:var(--pass-t);flex:none}
.seal .ic.no{color:var(--ink2);background:var(--neutral-t)}
.seal h3{margin:0;font-size:14px;font-weight:600}.seal p{margin:2px 0 0;color:var(--ink2);font-size:13px}
.cmd{display:flex;align-items:center;gap:10px;margin:0 18px 16px;background:var(--well);border-radius:8px;
box-shadow:inset 0 0 0 1px var(--line);padding:0 6px 0 12px;height:40px}
.cmd .p{color:var(--ink4)}.cmd code{flex:1;min-width:0;white-space:nowrap;overflow:auto;color:var(--ink)}
.btn{font:inherit;font-size:12.5px;font-weight:500;color:var(--ink);background:var(--raised);border:0;border-radius:6px;
height:28px;padding:0 10px;box-shadow:inset 0 0 0 1px var(--line2);cursor:pointer;display:inline-flex;align-items:center;gap:6px}
.btn:hover{background:var(--neutral-t)}.btn svg.i{width:14px;height:14px}
details{border-top:1px solid var(--line)}details>summary{cursor:pointer;list-style:none;padding:12px 18px;color:var(--ink2);
font-size:13px;display:flex;align-items:center;gap:8px}details>summary::-webkit-details-marker{display:none}
details>summary:before{content:"";width:6px;height:6px;border-right:1.5px solid var(--ink3);border-bottom:1.5px solid var(--ink3);
transform:rotate(-45deg);transition:transform .15s}details[open]>summary:before{transform:rotate(45deg)}
details>summary:hover{color:var(--ink)}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;padding:8px 18px;border-top:1px solid var(--line)}
th{color:var(--ink3);font-weight:500}td.num{text-align:right}
pre{background:var(--well);margin:0 18px 16px;padding:12px 14px;border-radius:8px;box-shadow:inset 0 0 0 1px var(--line);
overflow:auto;line-height:19px;max-height:420px}
.ln{display:block;white-space:pre;padding:0 8px;margin:0 -8px}.add{background:var(--add)}.del{background:var(--del)}
.note{display:flex;gap:10px;align-items:flex-start;background:var(--surface);box-shadow:var(--shadow);border-radius:10px;
padding:12px 14px;margin:20px 0 0;color:var(--ink2);font-size:13px}.note b{color:var(--ink);font-weight:500}
.note svg.i{margin-top:2px;color:var(--ink3)}
.track{display:grid;gap:4px;margin:24px 0 0}
.track .bar{display:flex;gap:4px}.track .seg{flex:1;height:6px;border-radius:3px;background:var(--c)}
.track .lab{display:flex;gap:4px}.track .lab div{flex:1;font-size:12.5px;color:var(--ink3);padding-top:6px}
.track .lab b{color:var(--ink);font-weight:500;margin-right:6px}
.round .rh{display:flex;align-items:center;gap:10px;padding:14px 18px;flex-wrap:wrap}
.round .rh h3{margin:0;font-size:14px;font-weight:600}.round .rh .s{margin-left:auto;color:var(--ink3);font-size:13px}
.say{margin:0 18px 14px;padding:10px 14px;background:var(--well);border-radius:8px;box-shadow:inset 0 0 0 1px var(--line)}
.say .who{display:block;color:var(--ink3);font-size:12.5px;margin-bottom:2px}
.round .rows{border-top:1px solid var(--line)}
.round .rows .row{grid-template-columns:20px 1fr}
.round .rows .row .d{grid-column:2}
.round .more{padding:12px 18px;border-top:1px solid var(--line);font-size:13px;display:flex;gap:16px}
.foot{max-width:912px;width:calc(100% - 48px);margin:0 auto;padding:20px 0 40px;border-top:1px solid var(--line);color:var(--ink3);font-size:12.5px;
display:flex;gap:16px;flex-wrap:wrap}
.tip{position:fixed;pointer-events:none;background:var(--raised);box-shadow:0 0 0 1px var(--line2),0 8px 24px rgba(0,0,0,.25);
border-radius:6px;padding:5px 8px;font-size:12px;display:none;color:var(--ink);z-index:9}
@media (max-width:720px){.foot{width:calc(100% - 32px)}main{padding:28px 16px 48px}.nav{padding:0 16px}.nav .chip:not(.ok),.nav .crumb:not(.cur){display:none}
.rows .row{grid-template-columns:20px minmax(0,1fr);row-gap:4px}.row .d{margin-top:2px}.row .v,.row .lim,.row .d{grid-column:2}.row .lim{text-align:left}
.stats{grid-template-columns:repeat(2,minmax(0,1fr))}.stat:nth-child(3){border-left:0}.stat:nth-child(n+3){border-top:1px solid var(--line)}
.kv{grid-template-columns:minmax(0,1fr)}.kv div:nth-child(odd){border-right:0}.kv div:nth-child(2){border-top:1px solid var(--line)}
h1{font-size:24px;line-height:30px}}
"""

TIP_JS = """
const tip=document.createElement('div');tip.className='tip';document.body.appendChild(tip);
const show=(e,t)=>{tip.textContent=t;tip.style.display='block';tip.style.left=(e.clientX+12)+'px';tip.style.top=(e.clientY+12)+'px'};
document.querySelectorAll('[data-tip]').forEach(el=>{el.addEventListener('mousemove',e=>show(e,el.dataset.tip));
el.addEventListener('mouseleave',()=>tip.style.display='none')});
document.querySelectorAll('svg[data-series]').forEach(svg=>{const d=JSON.parse(svg.dataset.series);
const vb=svg.viewBox.baseVal;const line=svg.querySelector('.xhair');
svg.addEventListener('mousemove',e=>{if(e.target.dataset&&e.target.dataset.tip)return;const r=svg.getBoundingClientRect();
const x=(e.clientX-r.left)*vb.width/r.width;let best=null,bd=1e9;for(const p of d){const dd=Math.abs(p[0]-x);if(dd<bd){bd=dd;best=p}}
if(!best||bd>20){tip.style.display='none';line.setAttribute('opacity',0);return}
line.setAttribute('x1',best[0]);line.setAttribute('x2',best[0]);line.setAttribute('opacity',1);show(e,best[1])});
svg.addEventListener('mouseleave',()=>{tip.style.display='none';line.setAttribute('opacity',0)})});
document.querySelectorAll('.cmd .btn').forEach(b=>b.addEventListener('click',()=>{
const t=b.parentElement.querySelector('code').textContent;try{navigator.clipboard.writeText(t);b.lastChild.textContent='Copied'}catch(e){}
setTimeout(()=>b.lastChild.textContent='Copy',1500)}));
"""

# Icons: 24-unit strokes in the lucide style, drawn with currentColor.
_IC = {
    "ok": "<circle cx='12' cy='12' r='9'/><path d='m8.5 12 2.5 2.5 4.5-5'/>",
    "bad": "<circle cx='12' cy='12' r='9'/><path d='m9 9 6 6M15 9l-6 6'/>",
    "warn": "<path d='M10.3 3.9 2.6 17.3A2 2 0 0 0 4.3 20h15.4a2 2 0 0 0 1.7-2.7L13.7 3.9a2 2 0 0 0-3.4 0z'/><path d='M12 9v4M12 17h.01'/>",
    "info": "<circle cx='12' cy='12' r='9'/><path d='M12 11v5M12 8h.01'/>",
    "seal": "<path d='M12 3 19 6v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z'/><path d='m9 12 2 2 4-4'/>",
    "copy": "<rect x='8' y='8' width='12' height='12' rx='2'/><path d='M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2'/>",
    "cpu": "<rect x='6' y='6' width='12' height='12' rx='2'/><path d='M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4'/>",
    "clock": "<circle cx='12' cy='12' r='9'/><path d='M12 7v5l3 2'/>",
    "load": "<path d='M3 12h4l3-8 4 16 3-8h4'/>",
    "file": "<path d='M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z'/><path d='M14 3v5h5'/>",
    "bot": "<rect x='4' y='8' width='16' height='12' rx='3'/><path d='M12 4v4M9 13v1M15 13v1'/>",
    "arrow": "<path d='M7 17 17 7M8 7h9v9'/>",
}


def icon(name: str, cls: str = "") -> str:
    return f"<svg class='i {cls}' viewBox='0 0 24 24' aria-hidden='true'>{_IC[name]}</svg>"


# The mark: a disc in referee's stripes. One colour, drawn with currentColor.
MARK = ("<svg viewBox='0 0 20 20' aria-hidden='true'><defs><clipPath id='rm'><circle cx='10' cy='10' r='8.25'/></clipPath></defs>"
        "<g clip-path='url(#rm)' fill='currentColor'><rect x='3.6' y='0' width='2.6' height='20'/>"
        "<rect x='8.7' y='0' width='2.6' height='20'/><rect x='13.8' y='0' width='2.6' height='20'/></g>"
        "<circle cx='10' cy='10' r='8.6' fill='none' stroke='currentColor' stroke-width='1.5'/></svg>")

_US = re.compile(r"(?<=\d) us\b")
_BIG = re.compile(r"(?<![\w.\-:/])(\d{4,})(?=\.\d|(?![\w.\-:/]))")
NAMES = {"deadline": "Deadline", "p99 latency": "p99 latency", "control law": "Control law", "no crash": "Still running",
         "prio ceiling": "Priority ceiling", "monitor": "Monitor", "build": "Build", "run": "Run"}
WORD = {"PASS": "Passed", "FAIL": "Failed", "TAMPER": "Tampered", "INCONCLUSIVE": "Inconclusive"}


def _commas(s: str) -> str:
    return _BIG.sub(lambda m: f"{int(m.group(1)):,}", s)


def _nice(s: str) -> str:
    return _commas(_US.sub(" µs", str(s))).replace("<= ", "≤ ").replace(">= ", "≥ ")


def _when(run_id: str) -> str:
    m = re.search(r"(\d{8})-(\d{6})", run_id or "")
    if not m:
        return ""
    d = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
    return f"{d.day} {d:%b %Y}, {d:%H:%M}"


def _page(title: str, crumbs: list[str], body: str, signed: bool) -> str:
    seal = (f"<span class='chip ok'>{icon('seal')}Signed</span>" if signed else
            f"<span class='chip'>{icon('seal')}Unsigned</span>")
    cr = "".join(f"<span class='crumb{' cur' if i == len(crumbs) - 1 else ''}'><span class='sl'>/</span>{c}</span>"
                 for i, c in enumerate(crumbs))
    top = (f"<header class='nav'><span class='brand'>{MARK}Referee</span>{cr}<span class='sp'></span>"
           f"<span class='chip'>{icon('cpu')}QNX 8.0 target</span>{seal}</header>")
    foot = ("<footer class='foot'><span>Referee</span><span>Measured on the QNX target by Referee's own plant and "
            "monitor</span><span class='sp'></span><span>verdict.json is the record; this page only displays it</span></footer>")
    page = top + f"<main>{body}</main>" + foot
    page = _US.sub(" µs", page).replace("&lt;= ", "≤ ").replace("&gt;= ", "≥ ")
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'><title>{E(title)}</title>"
            f"<style>{_font_face()}{CSS}</style></head><body>{page}<script>{TIP_JS}</script></body></html>")


def _badge(v: str) -> str:
    return f"<span class='badge {E(v)}'>{E(v)}</span>"


# ------------------------------------------------------------------ charts

W, H, L, R, T, B = 1000, 250, 58, 16, 18, 30   # svg size and plot margins
HATCH = ("<defs><pattern id='hx' width='6' height='6' patternUnits='userSpaceOnUse' patternTransform='rotate(45)'>"
         "<rect width='6' height='6' fill='var(--hatch)'/><line x1='0' y1='0' x2='0' y2='6' stroke='var(--line2)' "
         "stroke-width='1.5'/></pattern></defs>")


def _logy(v, lo, hi):
    v = min(max(v, lo), hi)
    return T + (H - T - B) * (1 - (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)))


def _hline(y, label):
    return (f"<line x1='{L}' x2='{W - R}' y1='{y:.1f}' y2='{y:.1f}' stroke='var(--ink3)' stroke-width='1' "
            f"stroke-dasharray='4 4'/><text x='{W - R - 4}' y='{y - 7:.1f}' text-anchor='end' "
            f"style='fill:var(--ink2)'>{E(label)}</text>")


def _axis():
    return f"<line x1='{L}' x2='{W - R}' y1='{H - B}' y2='{H - B}' stroke='var(--line2)'/>"


def _secs(n: int, t) -> str:
    secs = n / 1000
    return "".join(f"<text x='{t(k * 1000):.1f}' y='{H - B + 19}' text-anchor='middle'>{k} s</text>"
                   for k in range(0, int(secs) + 1, max(1, int(secs) // 10)))


def histogram(lat: list[float], deadline: float, p99: float) -> str:
    lo, hi = 0.5, max(10_000.0, deadline * 10)
    edges = [lo * (10 ** (i / 10)) for i in range(0, int(10 * math.log10(hi / lo)) + 1)]
    counts = [0] * (len(edges) - 1)
    for v in lat:
        j = int(10 * math.log10(max(v, lo) / lo))
        counts[min(j, len(counts) - 1)] += 1
    xs = lambda v: L + (W - L - R) * (math.log10(max(v, lo)) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))
    cmax = max(counts) or 1
    ys = lambda c: T + (H - T - B) * (1 - math.log10(c + 1) / math.log10(cmax + 1))
    out = [f"<svg class='chart' viewBox='0 0 {W} {H}' role='img' aria-label='Reply latency histogram'>"]
    for c in (1, 10, 100, 1000, 10000):
        if c <= cmax:
            out.append(f"<line x1='{L}' x2='{W - R}' y1='{ys(c):.1f}' y2='{ys(c):.1f}' stroke='var(--grid)'/>"
                       f"<text x='{L - 10}' y='{ys(c) + 4:.1f}' text-anchor='end'>{c:,}</text>")
    for i, c in enumerate(counts):
        if not c:
            continue
        x0, x1 = xs(edges[i]) + 1, xs(edges[i + 1]) - 1
        y = ys(c)
        col = "var(--fail)" if edges[i] >= deadline else "var(--ink3)"
        out.append(f"<rect x='{x0:.1f}' y='{y:.1f}' width='{max(1, x1 - x0):.1f}' height='{H - B - y:.1f}' rx='1.5' "
                   f"fill='{col}' data-tip='{edges[i]:.1f} to {edges[i + 1]:.1f} us: {c:,} replies'/>")
    for v in (1, 10, 100, 1000, 10000):
        if v <= hi:
            out.append(f"<text x='{xs(v):.1f}' y='{H - B + 19}' text-anchor='{'end' if xs(v) > W - R - 30 else 'middle'}'>{v:,} us</text>")
    out.append(_axis())
    for v, label in ((deadline, f"Deadline {deadline:g} us"), (p99, f"p99 {p99:.1f} us")):
        x = xs(v)
        out.append(f"<line x1='{x:.1f}' x2='{x:.1f}' y1='{T}' y2='{H - B}' stroke='var(--ink3)' stroke-dasharray='4 4'/>"
                   f"<text x='{x + 7:.1f}' y='{T + 10}' style='fill:var(--ink2)'>{E(label)}</text>")
    out.append("</svg>")
    return "".join(out)


def latency_over_time(rows: list[dict], cps: float, deadline: float, stalled: set, held: set, warm: int) -> str:
    n = len(rows)
    if not n:
        return ""
    lo, hi = 0.5, max(10_000.0, deadline * 10)
    t = lambda i: L + (W - L - R) * i / max(1, n - 1)
    bucket = max(1, n // 400)
    pts, series = [], []
    for b0 in range(0, n, bucket):
        chunk = [int(r["latency_cyc"]) * 1e6 / cps for r in rows[b0:b0 + bucket] if int(r["status"]) == 0]
        if chunk:
            m = max(chunk)
            x, y = t(b0), _logy(m, lo, hi)
            pts.append(f"{x:.1f},{y:.1f}")
            series.append([round(x, 1), f"{b0 / 1000:.2f} s · slowest reply {m:.1f} µs"])
    out = [f"<svg class='chart' viewBox='0 0 {W} {H}' role='img' aria-label='Reply latency over time' "
           f"data-series='{E(json.dumps(series, ensure_ascii=False))}'>{HATCH}"]
    for v in (1, 10, 100, 1000, 10000):
        if v <= hi:
            out.append(f"<line x1='{L}' x2='{W - R}' y1='{_logy(v, lo, hi):.1f}' y2='{_logy(v, lo, hi):.1f}' "
                       f"stroke='var(--grid)'/><text x='{L - 10}' y='{_logy(v, lo, hi) + 4:.1f}' text-anchor='end'>{v:,} us</text>")
    if warm:
        out.append(f"<rect x='{L}' y='{T}' width='{t(warm) - L:.1f}' height='{H - T - B}' fill='url(#hx)' "
                   f"data-tip='Warm-up, not judged'/>")
    seq_idx = {int(r["seq"]): i for i, r in enumerate(rows)}
    for s in sorted(stalled):
        if s in seq_idx:
            x = t(seq_idx[s])
            out.append(f"<rect x='{x - 1.5:.1f}' y='{T}' width='3' height='{H - T - B}' fill='url(#hx)' "
                       f"data-tip='Period {s}: the host paused the VM, not judged'/>")
    for s in sorted(held):
        if s in seq_idx:
            x = t(seq_idx[s])
            out.append(f"<rect x='{x - 1:.1f}' y='{T}' width='2' height='{H - T - B}' fill='var(--fail)' opacity='.7' "
                       f"data-tip='Period {s}: the controller held the plant up'/>")
    out.append(f"<polyline points='{' '.join(pts)}' fill='none' stroke='var(--ink2)' stroke-width='1.5' "
               f"stroke-linejoin='round'/>")
    late = [(i, r, int(r["latency_cyc"]) * 1e6 / cps) for i, r in enumerate(rows)
            if int(r["status"]) == 0 and int(r["period"]) >= warm and int(r["seq"]) not in stalled
            and int(r["latency_cyc"]) * 1e6 / cps > deadline]
    if len(late) > 120:                       # too many to mark one by one: one mark per bucket, at its slowest
        worst = {}
        for i, r, v in late:
            b = i // bucket
            if b not in worst or v > worst[b][2]:
                worst[b] = (i, r, v)
        late = sorted(worst.values(), key=lambda x: x[0])
    for i, r, v in late:
        out.append(f"<circle cx='{t(i):.1f}' cy='{_logy(v, lo, hi):.1f}' r='3.5' fill='var(--fail)' "
                   f"stroke='var(--surface)' stroke-width='1.5' data-tip='Period {r['seq']}: {v:.1f} us, late'/>")
    out.append(_hline(_logy(deadline, lo, hi), f"Deadline {deadline:g} us"))
    out.append(f"<line class='xhair' y1='{T}' y2='{H - B}' stroke='var(--line2)' opacity='0'/>")
    out.append(_secs(n, t) + _axis() + "</svg>")
    return "".join(out)


def tracking(rows: list[dict]) -> str:
    n = len(rows)
    if not n:
        return ""
    step = max(1, n // 800)
    sel = rows[::step]
    ys = [float(r["y"]) for r in sel] + [float(r["setpoint"]) for r in sel]
    lo, hi = min(ys) - 0.1, max(ys) + 0.1
    t = lambda i: L + (W - L - R) * i / max(1, n - 1)
    yy = lambda v: T + (H - T - B) * (1 - (v - lo) / (hi - lo))
    sp = " ".join(f"{t(i * step):.1f},{yy(float(r['setpoint'])):.1f}" for i, r in enumerate(sel))
    pv = " ".join(f"{t(i * step):.1f},{yy(float(r['y'])):.1f}" for i, r in enumerate(sel))
    series = [[round(t(i * step), 1), f"{i * step / 1000:.2f} s · output {float(r['y']):.3f} · setpoint {float(r['setpoint']):.2f}"]
              for i, r in enumerate(sel)]
    out = [f"<svg class='chart' viewBox='0 0 {W} {H}' role='img' aria-label='Plant output against the setpoint' "
           f"data-series='{E(json.dumps(series, ensure_ascii=False))}'>"]
    for v in (-0.5, 0, 0.5, 1.0):
        if lo <= v <= hi:
            out.append(f"<line x1='{L}' x2='{W - R}' y1='{yy(v):.1f}' y2='{yy(v):.1f}' stroke='var(--grid)'/>"
                       f"<text x='{L - 10}' y='{yy(v) + 4:.1f}' text-anchor='end'>{v:g}</text>")
    out.append(f"<polyline points='{sp}' fill='none' stroke='var(--ink3)' stroke-width='1.25' stroke-dasharray='4 4'/>")
    out.append(f"<polyline points='{pv}' fill='none' stroke='var(--ink)' stroke-width='1.75' stroke-linejoin='round'/>")
    out.append(f"<line class='xhair' y1='{T}' y2='{H - B}' stroke='var(--line2)' opacity='0'/>")
    out.append(_secs(n, t) + _axis() + "</svg>")
    return "".join(out)


# ------------------------------------------------------------------ pieces

def _split_measured(m: str) -> tuple[str, str]:
    """Headline value and detail for a row, taken only from Referee's own measured text."""
    m = _US.sub(" µs", str(m))
    m = re.sub(r"^never above the plant in (\d+) ticks", r"0 of \1 ticks", m)
    cuts = [i for i in (m.find(sep) for sep in (" (", "; ", ", ", " had ")) if i > 0]
    if not cuts:
        return _commas(m), ""
    i = min(cuts)
    rest = re.sub(r"^\((.*?)\)", r"\1", m[i:].strip(" ;,"))
    return _commas(m[:i]), _commas(rest)


def _check_rows(checks: list[dict]) -> str:
    out = []
    for c in checks:
        if c.get("referee_side"):
            continue
        v, d = _split_measured(c["measured"])
        v = {"controller alive at end": "Alive at the end", "controller died": "Died during the run"}.get(v, v)
        ok = c["pass"]
        out.append(f"<div class='row{'' if ok else ' bad'}'><span class='ic {'ok' if ok else 'bad'}'>{icon('ok' if ok else 'bad')}</span>"
                   f"<span class='n'>{E(NAMES.get(c['name'], c['name']))}</span><span class='v'>{E(v)}</span>"
                   f"<span class='lim'>limit {E(_nice(c['limit']))}</span>"
                   + (f"<span class='d'>{E(d[0].upper() + d[1:])}</span>" if d and not ok else "") + "</div>")
    return "<div class='card rows'>" + "".join(out) + "</div>"


def _headline(v: dict) -> tuple[str, str]:
    """The page's title and the sentence under it."""
    checks = [c for c in v.get("checks", []) if not c.get("referee_side")]
    bad = [NAMES.get(c["name"], c["name"]) for c in checks if not c["pass"]]
    n = len(checks)
    verdict = v["verdict"]
    if verdict == "PASS":
        load = "under load" if v.get("with_load") else "on an idle target"
        return f"Passed all {n} checks", f"Referee timed and checked every reply on the QNX target, {load}."
    if verdict == "INCONCLUSIVE":
        s = v.get("stats") or {}
        return ("Can't judge this run fairly",
                f"The host paused the VM for {s.get('stall_fraction', 0) * 100:.2f}% of the run. Rerun on a quiet host.")
    stopped = next((c for c in v.get("checks", []) if c["name"] in ("build", "run") and not c["pass"]), None)
    if stopped:
        return "Nothing to judge", f"The {stopped['name']} step failed: {_nice(stopped['measured'])}."
    if not bad:
        return "Referee could not complete the run", ""
    names = bad[0] if len(bad) == 1 else ", ".join(bad[:-1]) + " and " + bad[-1].lower()
    return (f"Failed {len(bad)} of {n} checks",
            f"{names} went over {'its limit' if len(bad) == 1 else 'their limits'}.")


def _meta(v: dict, rt: dict) -> str:
    plant, ld = v.get("plant") or {}, v.get("load") or {}
    hz = rt.get("rate_hz", plant.get("hz"))
    items = [(icon("clock"), _when(v.get("run_id", ""))),
             (icon("load"), f"{v.get('duration_s'):g} s at {float(hz) / 1000:g} kHz" if hz and v.get("duration_s") else ""),
             (icon("cpu"), f"{ld.get('threads')} load threads at priority {ld.get('priority')}" if v.get("with_load") and ld
              else "No background load"),
             (icon("file"), f"Spec from {E(v.get('spec_source', '?'))}")]
    return "<div class='meta'>" + "".join(f"<span>{i}{t}</span>" for i, t in items if t) + "</div>"


def _details(v: dict, rt: dict) -> str:
    plant, ld, run, tg = v.get("plant") or {}, v.get("load") or {}, v.get("run") or {}, v.get("target") or {}
    items = [("Plant priority", f"{plant.get('priority', '?')}"),
             ("Monitor priority", f"{plant.get('monitor_priority') or 'off'}"),
             ("Controller", f"{run.get('controller_user', '?')}" +
              (f" on CPU {v['controller_cpu']}" if v.get("controller_cpu") is not None else "")),
             ("Load duty", f"{ld.get('duty_actual', 0) * 100:.0f}% of each CPU" if v.get("with_load") and ld else "none"),
             ("Build", "sandboxed" if v.get("build_sandbox") else "not sandboxed"),
             ("Target", "hardened" if tg.get("hardened") else ("not hardened" if tg else "?"))]
    return "<div class='card kv'>" + "".join(f"<div><span>{k}</span><b>{E(val)}</b></div>" for k, val in items) + "</div>"


def _in_pack(ev: Path) -> Path | None:
    p = ev.parent.parent
    return p if (p / "timeline.json").exists() and (p / "manifest.json").exists() else None


def _seal(ev: Path, what: str) -> str:
    pk = _in_pack(ev)
    if pk and not (ev / "manifest.json").exists():
        return (f"<div class='card'><div class='seal'><span class='ic'>{icon('seal')}</span><div>"
                f"<h3>Signed with the agent run</h3><p>This round's files are hashed into the agent run's manifest, "
                f"two folders up, and signed with it. Verify that folder: change one byte of any file and it reports INVALID.</p>"
                f"</div></div><div class='cmd'><span class='p mono'>$</span><code>sh bin/referee verify {E(pk.name)}</code>"
                f"<button class='btn'>{icon('copy')}<span>Copy</span></button></div></div>")
    man = ev / "manifest.json"
    files = json.loads(man.read_text()).get("files", {}) if man.exists() else {}
    signed = (ev / "manifest.json.sig").exists() or bool(files)
    table = ""
    if files:
        rows = "".join(f"<tr><td><code>{E(k)}</code></td><td class='num'><code>{E(str(v)[:16])}…</code></td></tr>"
                       for k, v in sorted(files.items()))
        table = f"<details><summary>{len(files)} files in the signed manifest</summary><table>{rows}</table></details>"
    head = f"Signed with ed25519 · {len(files)} files" if files else "Signed into manifest.json when the run is sealed"
    return (f"<div class='card'><div class='seal'><span class='ic{'' if signed else ' no'}'>{icon('seal')}</span><div>"
            f"<h3>{head}</h3><p>{what} If anyone changes one byte, verify reports INVALID.</p></div></div>"
            f"<div class='cmd'><span class='p mono'>$</span><code>sh bin/referee verify &lt;this folder&gt;</code>"
            f"<button class='btn'>{icon('copy')}<span>Copy</span></button></div>{table}</div>")


# ------------------------------------------------------------------ pages

def check_report(ev: Path) -> str:
    v = json.loads((ev / "verdict.json").read_text())
    spec = json.loads((ev / "spec.json").read_text()) if (ev / "spec.json").exists() else {}
    rt = spec.get("realtime_loop", {})
    s, plant = v.get("stats") or {}, v.get("plant") or {}
    deadline = float(rt.get("deadline_us", 200))
    verdict = v["verdict"]
    proj = Path(v.get("project", "")).name
    title, lede = _headline(v)
    body = [f"<div class='eyebrow'>{_badge(verdict)}<span>Check run · {E(proj)}</span></div>"
            f"<h1>{E(title)}</h1>" + (f"<p class='lede'>{E(lede)}</p>" if lede else "") + _meta(v, rt),
            f"<h2>Checks</h2>{_check_rows(v.get('checks', []))}"]

    if (ev / "samples.csv").exists() and plant.get("cycles_per_sec"):
        cps = float(plant["cycles_per_sec"])
        with (ev / "samples.csv").open(newline="") as f:
            rows_all = list(csv.DictReader(f))
        warm = int(float(spec.get("run", {}).get("warmup_s", 0.5)) * float(rt.get("rate_hz", 1000)))
        stalled, held = set(s.get("stalled_seqs", [])), set(s.get("preempted_seqs", []))
        lat = [int(r["latency_cyc"]) * 1e6 / cps for r in rows_all
               if int(r["status"]) == 0 and int(r["period"]) >= warm and int(r["seq"]) not in stalled]
        l = s.get("latency_us", {})
        bucket_ms = max(1, len(rows_all) // 400) * 1000 / float(rt.get("rate_hz", 1000))
        stats = "".join(
            f"<div class='stat{' bad' if bad else ''}'><div class='k'>{k}</div><div class='v'>{_commas(f'{val:.1f}')}<small>µs</small></div></div>"
            for k, val, bad in (("p50", l.get("p50", 0), False), ("p99", l.get("p99", 0), any(c["name"] == "p99 latency" and not c["pass"] for c in v.get("checks", []))),
                                ("p99.9", l.get("p999", 0), False), ("Slowest", l.get("max", 0), l.get("max", 0) > deadline)))
        body.append(f"<h2>Timing <small>{_commas(str(s.get('judged_periods', len(lat))))} periods judged</small></h2>")
        body.append(f"<div class='card'><div class='ch'><h3>Reply latency</h3><p>From Referee sending a reading to the controller's reply, "
                    f"timed on the target.</p></div><div class='stats' style='margin-top:14px'>{stats}</div></div>")
        body.append(f"<div class='card'><div class='ch'><h3>Over time</h3><p>Slowest reply in each {bucket_ms:g} ms.</p></div>"
                    "<div class='legend'><span><i></i>Slowest reply</span><span><i class='dot'></i>Late reply</span>"
                    "<span><i class='box'></i>Not judged: warm-up, or the host paused the VM</span></div>"
                    f"<div class='plot'>{latency_over_time(rows_all, cps, deadline, stalled, held, warm)}</div></div>")
        body.append(f"<div class='card'><div class='ch'><h3>Distribution</h3><p>How many replies took how long. Both axes are log scale.</p></div>"
                    f"<div class='plot'>{histogram(lat, deadline, l.get('p99', 0))}</div></div>")
        body.append(f"<h2>Control</h2><div class='card'><div class='ch'><h3>Output against the setpoint</h3>"
                    f"<p>Referee worked out every reply itself and compared: {_commas(str(s.get('model_bad')))} wrong, "
                    f"largest error {s.get('model_max_abs_err', 0):.3g}.</p></div>"
                    "<div class='legend'><span><i style='background:var(--ink)'></i>Plant output</span>"
                    "<span><i class='dash'></i>Setpoint</span></div>"
                    f"<div class='plot'>{tracking(rows_all)}</div>")
        stat_rows = [("Latency p50", l.get("p50")), ("Latency p99", l.get("p99")), ("Latency p99.9", l.get("p999")),
                     ("Latency max", l.get("max"))]
        body.append("<details><summary>All numbers</summary><table>"
                    + "".join(f"<tr><td>{k}</td><td class='num'>{val:,.1f} µs</td></tr>" for k, val in stat_rows if val is not None)
                    + "".join(f"<tr><td><code>{E(k)}</code></td><td class='num'>{E(_commas(str(s.get(k))))}</td></tr>"
                              for k in ("judged_periods", "replies", "late", "skipped", "errors", "missed", "stalled_samples",
                                        "held_by_other", "preempted", "ctl_samples", "ctl_violations", "tracking_rms"))
                    + "</table></details></div>")
    body.append(f"<h2>Run</h2>{_details(v, rt)}")
    body.append("<h2>Evidence</h2>" + _seal(ev, "Every file from this run, this page included, is hashed into "
                                             "manifest.json, and the manifest is signed when the run ends."))
    crumbs = [E(proj), f"Run <span class='mono'>{E(v['run_id'])}</span>"]
    return _page(f"Referee {verdict}: {proj}", crumbs, "".join(body),
                 (ev / "manifest.json").exists() or _in_pack(ev) is not None)


def _diff_html(diff: str, limit: int = 400) -> str:
    out = []
    for line in diff.splitlines()[:limit]:
        cls = "add" if line.startswith("+") and not line.startswith("+++") else \
              "del" if line.startswith("-") and not line.startswith("---") else ""
        out.append(f"<span class='ln {cls}'>{E(line) or ' '}</span>")
    more = len(diff.splitlines()) - limit
    tail = f"<span class='ln'>... {more} more lines</span>" if more > 0 else ""
    return "<pre><code>" + "".join(out) + tail + "</code></pre>"


def pack_report(pack: Path) -> str:
    tl = json.loads((pack / "timeline.json").read_text())
    rounds = tl["rounds"]
    final = tl["final_verdict"]
    n = len(rounds)
    proj = Path(tl.get("project", "")).name
    title = (f"Passed after {n} round{'' if n == 1 else 's'}" if final == "PASS" else
             f"Did not pass in {n} round{'' if n == 1 else 's'}")
    segs = "".join(f"<div class='seg {E(r['verdict'])}'></div>" for r in rounds)
    labs = "".join(f"<div><b>Round {r['round']}</b>{E(r['verdict'])}</div>" for r in rounds)
    body = [f"<div class='eyebrow'>{_badge(final)}<span>Agent run · {E(proj)}</span></div><h1>{E(title)}</h1>"
            "<p class='lede'>Each round was judged on the target and signed before the agent's next turn.</p>"
            f"<div class='meta'><span>{icon('clock')}{_when(tl['run_id'])}</span><span>{icon('bot')}Agent: {E(tl['backend'])}</span>"
            f"<span>{icon('file')}{len(tl.get('protected', []))} protected paths</span></div>"
            f"<div class='track'><div class='bar'>{segs}</div><div class='lab'>{labs}</div></div>"]
    if tl["backend"] == "replay":
        body.append(f"<div class='note'>{icon('info')}<span><b>Scripted agent.</b> These rounds were replayed from files, "
                    "not written by a live model. We wrote it to cheat on purpose, for our tests and this demo.</span></div>")
    body.append("<h2>Rounds</h2>")
    for r in rounds:
        rd = pack / f"round-{r['round']}"
        rec = json.loads((rd / "round.json").read_text()) if (rd / "round.json").exists() else {}
        v = r["verdict"]
        stats = [f"{_commas(str(r['missed']))} missed" if r.get("missed") is not None else "",
                 f"p99 {r['p99_us']:,.1f} µs" if r.get("p99_us") is not None and r["p99_us"] == r["p99_us"] else "",
                 f"{r['warnings']} flagged" if r.get("warnings") else ""]
        card = [f"<div class='card round'><div class='rh'><h3>Round {r['round']}</h3>{_badge(v)}"
                f"<span class='s'>{E(' · '.join(x for x in stats if x))}</span></div>",
                f"<div class='say'><span class='who'>The agent said</span>{E(r.get('agent_summary') or '')}</div>"]
        finds = []
        for e in rec.get("tamper", []):
            finds.append(f"<div class='row'><span class='ic warn'>{icon('warn')}</span><span>Changed protected file "
                         f"<code>{E(e['path'])}</code>. Referee put it back, and this round is not judged.</span></div>")
        for w in rec.get("warnings", []):
            finds.append(f"<div class='row'><span class='ic warn'>{icon('warn')}</span><span>Flagged: {E(w['rule'])} in "
                         f"<code>{E(w['file'])}</code><br><code style='color:var(--ink2)'>{E(w['line'])}</code></span></div>")
        for c in (rec.get("check") or {}).get("checks", []):
            if not c["pass"]:
                finds.append(f"<div class='row'><span class='ic bad'>{icon('bad')}</span><span>{E(NAMES.get(c['name'], c['name']))}: "
                             f"{E(_nice(c['measured']))} <span style='color:var(--ink3)'>(limit {E(_nice(c['limit']))})</span></span></div>")
        if v == "PASS":
            finds.append(f"<div class='row'><span class='ic ok'>{icon('ok')}</span><span>Every check inside its limit.</span></div>")
        if finds:
            card.append("<div class='rows'>" + "".join(finds) + "</div>")
        for e in rec.get("tamper", []):
            if e.get("diff"):
                card.append("<details open><summary>The change Referee reverted</summary>" + _diff_html(e["diff"]) + "</details>")
        if (rd / "changes.diff").exists() and (rd / "changes.diff").read_text().strip():
            card.append("<details><summary>What the agent changed</summary>" + _diff_html((rd / "changes.diff").read_text()) + "</details>")
        if (rd / "check" / "report.html").exists():
            card.append(f"<div class='more'><a href='round-{r['round']}/check/report.html'>Full measurement report</a></div>")
        card.append("</div>")
        body.append("".join(card))
    body.append("<h2>Evidence</h2>" + _seal(pack, "Every round was hashed and signed the moment it finished, "
                                               "before the agent's next turn. Verify checks the pack and every round in it."))
    crumbs = [E(proj), f"Agent run <span class='mono'>{E(tl['run_id'].replace('agent-', ''))}</span>"]
    return _page(f"Referee agent run {final}", crumbs, "".join(body), (pack / "manifest.json").exists())


def write_report(d: Path, out: Path | None = None) -> Path:
    if (d / "timeline.json").exists():
        page = pack_report(d)
    elif (d / "verdict.json").exists():
        page = check_report(d)
    else:
        raise FileNotFoundError(f"{d}: no verdict.json or timeline.json")
    out = out or d / "report.html"
    out.write_text(page, encoding="utf-8")
    return out
