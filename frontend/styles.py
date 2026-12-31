"""Visual system for Job Saathi.

Idea: a resume on a drafting table. Dot-grid paper, ink-navy type, frosted-glass
panels, and a highlighter-yellow marker for the things a recruiter would circle.
"""

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,600;12..96,700;12..96,800&family=Figtree:wght@400;500;600;700&display=swap');

:root {
    --ink: #0F172A;
    --muted: #55607A;
    --marker: #FFD43B;
    --marker-deep: #C79A00;
    --cobalt: #2447F9;
    --pass: #0E9F6E;
    --warn: #D97706;
    --fail: #DC3B45;
    --glass: rgba(255, 255, 255, 0.66);
    --glass-strong: rgba(255, 255, 255, 0.88);
    --edge: rgba(15, 23, 42, 0.09);
    --line: rgba(15, 23, 42, 0.1);
    --depth: 0 1px 0 rgba(255,255,255,0.95) inset, 0 22px 42px -24px rgba(15,23,42,0.38), 0 2px 5px rgba(15,23,42,0.05);
}

/* ---------- Page: dot-grid drafting paper ---------- */
.stApp {
    background:
        radial-gradient(rgba(15,23,42,0.14) 1px, transparent 1.5px) 0 0 / 22px 22px,
        radial-gradient(760px 520px at 100% 0%, rgba(255,212,59,0.34) 0%, rgba(255,212,59,0) 62%),
        radial-gradient(820px 620px at 0% 100%, rgba(36,71,249,0.16) 0%, rgba(36,71,249,0) 62%),
        #F2F4F7;
    background-attachment: fixed;
}
html, body, .stApp, .stMarkdown, [data-testid="stMarkdownContainer"], [data-testid="stCaptionContainer"], p, li, label, input, textarea, button {
    font-family: 'Figtree', 'Segoe UI', sans-serif;
    color: var(--ink);
}
h1, h2, h3, h4, [data-testid="stHeading"] h1, [data-testid="stHeading"] h2, [data-testid="stHeading"] h3, [data-testid="stHeading"] h4,
[data-testid="stMarkdownContainer"] h1, [data-testid="stMarkdownContainer"] h2, [data-testid="stMarkdownContainer"] h3, [data-testid="stMarkdownContainer"] h4 {
    font-family: 'Bricolage Grotesque', 'Figtree', sans-serif !important; color: var(--ink); letter-spacing: -0.02em; }
h3 { font-size: 1.4rem; font-weight: 700; }
h4 { font-size: 1.06rem; font-weight: 600; }
p, li { line-height: 1.6; }
[data-testid="stHeaderActionElements"], h1 > a, h2 > a, h3 > a, h4 > a, [data-testid="StyledLinkIconContainer"] > a { display: none !important; }
.block-container { max-width: 1220px; padding: 1.4rem 2rem 3rem; }
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"] { display: none !important; }
header[data-testid="stHeader"] { background: transparent; height: 0; }
[data-testid="collapsedControl"], section[data-testid="stSidebar"] { display: none; }

/* ---------- Top bar ---------- */
.topbar { display: flex; align-items: center; justify-content: space-between; padding: 4px 4px 18px; }
.brand { display: flex; align-items: center; gap: 13px; }
.brand-mark { position: relative; width: 44px; height: 44px; border-radius: 11px; display: grid; place-items: center; color: #fff;
    font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; font-size: 1.05rem; letter-spacing: -0.04em;
    background: var(--ink); transform: rotate(-4deg);
    box-shadow: 4px 4px 0 var(--marker), 0 14px 22px -10px rgba(15,23,42,0.6); }
.brand-name { font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; font-size: 1.45rem; line-height: 1.05; letter-spacing: -0.03em; }
.brand-sub { font-size: 0.9rem; color: var(--muted); font-weight: 500; }
.topbar-note { font-size: 0.86rem; color: var(--muted); padding: 7px 14px; border-radius: 999px; background: var(--glass);
    backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px); border: 1px solid var(--edge); }

/* ---------- Tabs ---------- */
[data-testid="stTabs"] [role="tablist"] { gap: 2px !important; padding: 5px !important; background: var(--glass); display: flex; flex-wrap: wrap; backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px); border: 1px solid var(--edge); border-radius: 13px; box-shadow: var(--depth); width: fit-content; max-width: 100%; }
[data-testid="stTabs"] [role="tab"] { height: auto !important; padding: 9px 16px !important; border-radius: 9px !important; background: transparent; color: var(--muted); white-space: nowrap; }
[data-testid="stTabs"] [role="tab"] p { font-size: 0.95rem; color: inherit; font-weight: 600; }
[data-testid="stTabs"] [role="tab"]:hover { color: var(--ink); background: rgba(15,23,42,0.06); }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] { color: #fff !important; background: var(--ink) !important;
    box-shadow: 0 3px 0 var(--marker), 0 12px 18px -10px rgba(15,23,42,0.7); }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p, [data-testid="stTabs"] [role="tab"][aria-selected="true"] div { color: #fff !important; }
[data-testid="stTabs"] [data-baseweb="tab-highlight"], [data-testid="stTabs"] [data-baseweb="tab-border"], [data-testid="stTabs"] [role="tab"] > div[data-rac] { display: none !important; }
[data-testid="stTabs"] [role="tablist"] { border: 1px solid var(--edge) !important; border-radius: 13px !important; overflow: visible !important; }
[data-testid="stTabs"] [role="tab"] { border: none !important; cursor: pointer; margin: 0 !important; }
[data-testid="stTabs"] [role="tabpanel"] { padding-top: 1.7rem; }

/* ---------- Glass surfaces ---------- */
.glass, [data-testid="stForm"], [data-testid="stExpander"] details, [data-testid="stChatMessage"] {
    background: var(--glass); backdrop-filter: blur(18px) saturate(150%); -webkit-backdrop-filter: blur(18px) saturate(150%);
    border: 1px solid var(--edge) !important; border-radius: 14px; box-shadow: var(--depth); }
.glass { padding: 24px 26px; margin-bottom: 18px; }
.glass h4 { margin: 0 0 14px; padding: 0; }
[data-testid="stForm"] { padding: 22px 24px; }
[data-testid="stExpander"] details { border-radius: 12px; }
[data-testid="stExpander"] summary { font-weight: 600; padding: 13px 18px; }
[data-testid="stExpander"] summary p { font-weight: 600; font-size: 0.98rem; }
[data-testid="stChatMessage"] { padding: 16px 20px; }
.lift { transition: transform .22s ease, box-shadow .22s ease; }
.lift:hover { transform: translateY(-3px); box-shadow: 0 1px 0 rgba(255,255,255,0.95) inset, 0 30px 48px -24px rgba(15,23,42,0.48), 0 3px 8px rgba(15,23,42,0.06); }

/* ---------- Inputs ---------- */
[data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div,
[data-testid="stTextInputRootElement"], [data-testid="stTextAreaRootElement"], [data-testid="stSelectbox"] [role="combobox"] {
    background: var(--glass-strong) !important; border-radius: 10px !important; border: 1px solid var(--line) !important;
    box-shadow: 0 1px 2px rgba(15,23,42,0.06) inset; }
[data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within,
[data-testid="stTextInputRootElement"]:focus-within, [data-testid="stTextAreaRootElement"]:focus-within {
    border-color: var(--ink) !important; box-shadow: 0 0 0 3px rgba(255,212,59,0.65); }
[data-baseweb="input"] input, [data-baseweb="textarea"] textarea,
[data-testid="stTextInputRootElement"] input, [data-testid="stTextAreaRootElement"] textarea { background: transparent !important; color: var(--ink); font-family: 'Figtree', sans-serif; }
.stTextInput label p, .stTextArea label p, .stSelectbox label p, .stFileUploader label p, .stNumberInput label p { font-weight: 600; font-size: 0.9rem; color: var(--ink); }
[data-testid="stFileUploader"] section { background: rgba(255,255,255,0.75); border: 1.5px dashed rgba(15,23,42,0.4); border-radius: 12px; padding: 22px; }
[data-testid="stFileUploader"] section:hover { border-color: var(--ink); background: rgba(255,255,255,0.95); }

/* ---------- Buttons: raised keys that press down ---------- */
.stButton > button, .stLinkButton > a, .stDownloadButton > button {
    border-radius: 10px; font-weight: 600; padding: 0.55rem 1.1rem; border: 1px solid rgba(15,23,42,0.22);
    background: #fff; color: var(--ink);
    box-shadow: 0 3px 0 rgba(15,23,42,0.22), 0 10px 16px -10px rgba(15,23,42,0.4);
    transition: transform .1s ease, box-shadow .1s ease; }
.stButton > button:hover, .stLinkButton > a:hover, .stDownloadButton > button:hover { border-color: var(--ink); color: var(--ink); transform: translateY(-1px); }
.stButton > button:active, .stLinkButton > a:active, .stDownloadButton > button:active { transform: translateY(3px); box-shadow: 0 0 0 rgba(15,23,42,0.22), 0 4px 8px -6px rgba(15,23,42,0.4); }
.stButton > button[kind="primary"], button[kind="secondaryFormSubmit"], button[kind="primaryFormSubmit"] {
    background: var(--marker); color: var(--ink); border: 1px solid var(--ink); border-radius: 10px; font-weight: 700;
    box-shadow: 0 4px 0 var(--ink), 0 16px 22px -12px rgba(15,23,42,0.55);
    transition: transform .1s ease, box-shadow .1s ease; }
.stButton > button[kind="primary"]:hover, button[kind="secondaryFormSubmit"]:hover { background: #FFDD5E; color: var(--ink); border-color: var(--ink); transform: translateY(-1px); }
.stButton > button[kind="primary"]:active, button[kind="secondaryFormSubmit"]:active { transform: translateY(4px); box-shadow: 0 0 0 var(--ink), 0 6px 10px -8px rgba(15,23,42,0.55); }
.stButton > button[kind="primary"] p, button[kind="secondaryFormSubmit"] p { color: var(--ink); font-weight: 700; }
.stButton > button:disabled { opacity: 0.5; box-shadow: none; }
.stButton > button:focus-visible, button[kind="secondaryFormSubmit"]:focus-visible, .stLinkButton > a:focus-visible { outline: 3px solid var(--cobalt); outline-offset: 2px; }

[data-testid="stAlert"] { border-radius: 12px; border: 1px solid var(--edge); backdrop-filter: blur(14px); }

/* ---------- Hero ---------- */
.hero-title { font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; font-size: clamp(2.4rem, 4.6vw, 4rem); line-height: 1.0; letter-spacing: -0.045em; margin: 10px 0 18px; }
.hero-lead { font-size: 1.12rem; color: var(--muted); max-width: 33rem; margin-bottom: 22px; }
.hero-points { display: grid; gap: 10px; margin: 0 0 6px; padding: 0; list-style: none; }
.hero-points li { display: flex; gap: 10px; align-items: flex-start; font-size: 0.98rem; }
.tick { flex: none; width: 20px; height: 20px; margin-top: 2px; border-radius: 5px; background: var(--marker); border: 1px solid var(--ink);
    box-shadow: 2px 2px 0 var(--ink); position: relative; }
.tick::after { content: ''; position: absolute; left: 6px; top: 2px; width: 5px; height: 9px; border: solid var(--ink); border-width: 0 2.2px 2.2px 0; transform: rotate(45deg); }

/* 3D resume being scanned */
.scene { perspective: 1400px; height: 540px; position: relative; display: grid; place-items: center; }
.stage { position: relative; width: 340px; height: 452px; transform-style: preserve-3d; transform: rotateX(52deg) rotateZ(-32deg) translateZ(0); }
.sheet { position: absolute; inset: 0; background: #fff; border-radius: 6px; padding: 30px 28px; overflow: hidden; transform: translateZ(40px);
    box-shadow: 0 0 0 1px rgba(15,23,42,0.08); }
.stack { position: absolute; inset: 0; border-radius: 6px; background: #fff; box-shadow: 0 0 0 1px rgba(15,23,42,0.1); }
.stack.s1 { transform: translateZ(20px) translate(8px, 8px); background: #F6F7FA; }
.stack.s2 { transform: translateZ(0) translate(16px, 16px); background: #ECEEF3; box-shadow: 0 0 0 1px rgba(15,23,42,0.1), 40px 60px 60px rgba(15,23,42,0.3); }
.sheet .sk { height: 8px; border-radius: 2px; background: #E3E7EE; margin-bottom: 9px; }
.sheet .sk.name { height: 17px; width: 58%; background: var(--ink); margin-bottom: 10px; }
.sheet .sk.head { height: 9px; width: 30%; background: var(--ink); margin: 20px 0 12px; }
.sheet .sk.hit { background: linear-gradient(90deg, var(--marker) 0 44%, #E3E7EE 44%); }
.sheet .w40 { width: 40%; } .sheet .w55 { width: 55%; } .sheet .w70 { width: 70%; } .sheet .w85 { width: 85%; } .sheet .w95 { width: 95%; }
.beam { position: absolute; left: 0; right: 0; top: 0; height: 64px; pointer-events: none;
    background: linear-gradient(180deg, rgba(36,71,249,0) 0%, rgba(36,71,249,0.16) 85%, rgba(36,71,249,0.9) 100%);
    border-bottom: 2px solid var(--cobalt); animation: scan 4.5s cubic-bezier(.45,0,.55,1) infinite; }
@keyframes scan { 0% { transform: translateY(-70px); } 70%, 100% { transform: translateY(460px); } }
.float { position: absolute; background: rgba(255,255,255,0.74); backdrop-filter: blur(16px) saturate(160%); -webkit-backdrop-filter: blur(16px) saturate(160%);
    border: 1px solid rgba(15,23,42,0.12); border-radius: 12px; padding: 12px 16px; font-size: 0.88rem; font-weight: 600; color: var(--ink);
    box-shadow: 0 22px 36px -16px rgba(15,23,42,0.5), 0 1px 0 #fff inset; white-space: nowrap; }
.float small { display: block; font-weight: 500; color: var(--muted); font-size: 0.78rem; }
.float.score { top: 46px; right: 6px; display: flex; align-items: center; gap: 12px; }
.float.keys { bottom: 120px; left: 0; }
.float.fix { bottom: 34px; right: 26px; display: flex; align-items: center; gap: 10px; }
.dot { width: 10px; height: 10px; border-radius: 2px; background: var(--marker); border: 1px solid var(--ink); }
.mini-ring { width: 44px; height: 44px; border-radius: 50%; display: grid; place-items: center; font-family: 'Bricolage Grotesque', sans-serif; font-size: 0.9rem; font-weight: 700;
    background: radial-gradient(closest-side, #fff 72%, transparent 74%), conic-gradient(var(--pass) 86%, #E3E7EE 0); }
@media (prefers-reduced-motion: reduce) { .beam { animation: none; transform: translateY(180px); } .lift, .stButton > button { transition: none; } }
@media (max-width: 900px) { .scene { display: none; } .block-container { padding: 1rem 1rem 2rem; } .topbar-note { display: none; } }

/* ---------- Score ---------- */
.score-wrap { display: flex; align-items: center; gap: 26px; flex-wrap: wrap; }
.ring { position: relative; width: 190px; height: 190px; flex: none; border-radius: 50%;
    background: #fff; border: 1px solid rgba(15,23,42,0.1); box-shadow: 0 7px 0 rgba(15,23,42,0.12), 0 30px 36px -18px rgba(15,23,42,0.45); }
.ring svg { position: absolute; inset: 14px; width: 162px; height: 162px; transform: rotate(-90deg); }
.ring .num { position: absolute; inset: 0; display: grid; place-items: center; text-align: center; font-family: 'Bricolage Grotesque', sans-serif; }
.ring .num b { font-size: 3.3rem; font-weight: 800; line-height: 1; letter-spacing: -0.05em; font-variant-numeric: tabular-nums; color: var(--ink); }
.ring .num span { display: block; font-size: 0.8rem; color: var(--muted); font-family: 'Figtree', sans-serif; margin-top: 4px; }
.verdict { font-family: 'Bricolage Grotesque', sans-serif; font-size: 1.55rem; font-weight: 700; margin: 0 0 6px; display: inline;
    background: linear-gradient(transparent 58%, var(--marker) 58%); padding: 0 4px; }
.fine { font-size: 0.86rem; color: var(--muted); }
.bar-row { display: grid; grid-template-columns: 170px 1fr 56px; gap: 14px; align-items: center; margin-bottom: 13px; font-size: 0.94rem; }
.bar-row .val { text-align: right; font-weight: 700; font-variant-numeric: tabular-nums; }
.track { height: 12px; border-radius: 4px; background: rgba(15,23,42,0.08); box-shadow: 0 1px 2px rgba(15,23,42,0.16) inset; overflow: hidden; }
.fill { height: 100%; border-radius: 4px; }
.good { background: var(--pass); } .mid { background: var(--warn); } .bad { background: var(--fail); }
.t-good { color: #0A7A54; } .t-mid { color: #A85B04; } .t-bad { color: #B92B35; }

.stats { display: grid; grid-template-columns: repeat(5, 1fr); gap: 14px; margin-bottom: 18px; }
.stat { padding: 16px 18px; background: var(--glass); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px); border: 1px solid var(--edge); border-radius: 12px; box-shadow: var(--depth); }
.stat b { display: block; font-family: 'Bricolage Grotesque', sans-serif; font-size: 1.8rem; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1.15; }
.stat span { font-size: 0.85rem; color: var(--muted); }
@media (max-width: 900px) { .stats { grid-template-columns: repeat(2, 1fr); } .bar-row { grid-template-columns: 120px 1fr 48px; } }

/* ---------- Lists, chips, checks ---------- */
.fix-item { display: grid; grid-template-columns: 26px 1fr; gap: 12px; padding: 12px 0; border-top: 1px solid var(--line); }
.fix-item:first-of-type { border-top: 0; padding-top: 0; }
.fix-n { width: 26px; height: 26px; border-radius: 6px; display: grid; place-items: center; font-size: 0.82rem; font-weight: 700; color: var(--ink);
    background: var(--marker); border: 1px solid var(--ink); box-shadow: 2px 2px 0 var(--ink); }
.fix-item b { display: block; } .fix-item small { color: var(--muted); font-size: 0.84rem; }
.chips { display: flex; flex-wrap: wrap; gap: 7px; }
.chip { padding: 4px 11px; border-radius: 6px; font-size: 0.85rem; font-weight: 500; background: rgba(255,255,255,0.85); border: 1px solid rgba(15,23,42,0.16); }
.chip.have { background: rgba(14,159,110,0.12); border-color: rgba(14,159,110,0.4); color: #0A6F4D; }
.chip.miss { background: rgba(220,59,69,0.09); border-color: rgba(220,59,69,0.36); color: #A9252F; }
.chip.role { background: var(--marker); border-color: var(--ink); color: var(--ink); font-weight: 600; }
.check { display: grid; grid-template-columns: 22px 1fr; gap: 12px; padding: 10px 0; border-top: 1px solid var(--line); font-size: 0.94rem; }
.check:first-child { border-top: 0; }
.mark { width: 20px; height: 20px; border-radius: 5px; margin-top: 2px; position: relative; }
.mark.ok { background: var(--pass); } .mark.no { background: var(--fail); }
.mark.ok::after { content: ''; position: absolute; left: 7px; top: 4px; width: 4px; height: 8px; border: solid #fff; border-width: 0 2px 2px 0; transform: rotate(45deg); }
.mark.no::after { content: ''; position: absolute; left: 5px; top: 9px; width: 10px; height: 2px; background: #fff; border-radius: 1px; }
.check small { display: block; color: var(--muted); }
.check .how { color: var(--ink); margin-top: 2px; }
.rewrite { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-bottom: 12px; }
.rewrite > div { padding: 14px 16px; border-radius: 10px; font-size: 0.93rem; }
.rewrite .was { background: rgba(15,23,42,0.04); border: 1px solid var(--line); color: var(--muted); }
.rewrite .now { background: rgba(255,212,59,0.3); border: 1px solid rgba(199,154,0,0.6); }
.rewrite small { display: block; font-weight: 700; margin-bottom: 4px; color: var(--ink); }
@media (max-width: 760px) { .rewrite { grid-template-columns: 1fr; } }

/* ---------- Job cards ---------- */
.job { padding: 20px 24px; margin-bottom: 10px; }
.job-top { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; }
.job h4 { margin: 0 0 4px; font-size: 1.12rem; }
.job .org { color: var(--muted); font-size: 0.93rem; }
.job .org b { color: var(--ink); font-weight: 600; }
.job .desc { margin: 12px 0; font-size: 0.93rem; color: #333C52; }
.job .pay { font-weight: 700; white-space: nowrap; font-size: 0.93rem; }
.badge { display: inline-block; padding: 3px 10px; border-radius: 6px; font-size: 0.8rem; font-weight: 600; white-space: nowrap;
    background: var(--ink); color: #fff; }
.section-lead { color: var(--muted); margin: -6px 0 18px; }
.foot { text-align: center; color: var(--muted); font-size: 0.85rem; margin-top: 44px; }

/* ---------- Resume builder ---------- */
.tpl-img { display: block; width: 100%; background: #fff; border-radius: 4px; border: 1px solid rgba(15,23,42,0.14);
    box-shadow: 3px 3px 0 #E6E9EF, 6px 6px 0 #D9DDE6, 0 22px 30px -16px rgba(15,23,42,0.45); transition: transform .22s ease; }
.tpl-img:hover { transform: translateY(-4px) rotate(-1deg); }
.tpl-name { font-family: 'Bricolage Grotesque', sans-serif; font-weight: 700; font-size: 1.05rem; margin: 12px 0 0; }
.tpl-for { font-size: 0.82rem; font-weight: 600; color: var(--ink); background: linear-gradient(transparent 55%, var(--marker) 55%); display: inline; }
.tpl-blurb { font-size: 0.86rem; color: var(--muted); margin: 6px 0 10px; line-height: 1.45; min-height: 5.2em; }
.steps { counter-reset: step; display: grid; gap: 8px; padding: 0; margin: 0; list-style: none; font-size: 0.93rem; }
.steps li { counter-increment: step; display: grid; grid-template-columns: 24px 1fr; gap: 10px; }
.steps li::before { content: counter(step); width: 22px; height: 22px; border-radius: 5px; display: grid; place-items: center; font-size: 0.78rem; font-weight: 700;
    background: var(--marker); border: 1px solid var(--ink); }
[data-testid="stCodeBlock"] pre { border-radius: 12px; max-height: 520px; border: 1px solid var(--edge); }
</style>
"""

HERO_SCENE = """
<div class="scene" aria-hidden="true">
  <div class="stage">
    <div class="stack s2"></div><div class="stack s1"></div>
    <div class="sheet">
      <div class="sk name"></div><div class="sk w70"></div>
      <div class="sk head"></div><div class="sk w95 hit"></div><div class="sk w85"></div><div class="sk w70 hit"></div>
      <div class="sk head"></div><div class="sk w95"></div><div class="sk w85 hit"></div><div class="sk w55"></div><div class="sk w95"></div><div class="sk w70"></div>
      <div class="sk head"></div><div class="sk w85 hit"></div><div class="sk w40"></div><div class="sk w70"></div>
      <div class="beam"></div>
    </div>
  </div>
  <div class="float score"><div class="mini-ring">86</div><div>ATS score<small>Sample report</small></div></div>
  <div class="float keys">14 of 18 keywords matched<small>against the job description</small></div>
  <div class="float fix"><span class="dot"></span><div>Add numbers to 3 bullets<small>Impact</small></div></div>
</div>
"""

OVERLEAF_BUTTON = """
<link href="https://fonts.googleapis.com/css2?family=Figtree:wght@700&display=swap" rel="stylesheet">
<form action="https://www.overleaf.com/docs" method="post" target="_blank" style="margin:0">
  <textarea name="snip" style="display:none">__SNIP__</textarea>
  <input type="hidden" name="snip_name" value="__NAME__">
  <button type="submit" style="width:100%; font-family:'Figtree','Segoe UI',sans-serif; font-weight:700; font-size:16px; color:#0F172A;
    background:#FFD43B; border:1px solid #0F172A; border-radius:10px; padding:10px 18px; cursor:pointer; box-shadow:0 4px 0 #0F172A;">
    Open in Overleaf</button>
</form>
"""
