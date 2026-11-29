"""Builds how-it-works.html from the real backend code, so line numbers always match.

Run from the repo root:  python tools/build_how_it_works.py
"""

import html
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "backend")


def lines_of(path):
    with open(os.path.join(B, path), encoding="utf-8") as f:
        return f.read().split("\n")


def find(path, text):
    for i, line in enumerate(lines_of(path), 1):
        if text in line:
            return i
    raise ValueError(f"{text!r} not found in {path}")


def code(path, start_text, end_text, highlight_texts):
    src = lines_of(path)
    a, b = find(path, start_text), find(path, end_text)
    hl = set()
    for t in highlight_texts:
        for i in range(a, b + 1):
            if t in src[i - 1]:
                hl.add(i)
                break
        else:
            raise ValueError(f"highlight {t!r} not in {path} {a}-{b}")
    rows = "".join(
        f'<span{" class=hl" if i in hl else ""}><i>{i}</i>{html.escape(src[i - 1]) or " "}</span>'
        for i in range(a, b + 1)
    )
    return (f'<div class="cap">backend/{path} · lines {a}–{b}</div>'
            f'<pre class="code" tabindex="0">{rows}</pre>'), a, b


def L(path, text):
    return find(path, text)


R, M, C = "app/router.py", "app/main.py", "app/connectors.py"

c1, *_ = code(M, '@app.post("/api/requests")', '"guest_reply": _guest_reply', [
    "decision = route(", "connectors.deliver(", "store.save_request(", '"guest_reply"'])
c2, *_ = code(R, "def route(message", "staff paged immediately", [
    "term = check_emergency(message)", "if term:", 'urgency="emergency"', "needs_human=True"])
c3, *_ = code(R, 'AI_SYSTEM_PROMPT = """', '"language": "ISO code"', [
    "Departments:", "Guests may write in any language", "Reply with ONLY a JSON object"])
c3b, *_ = code(R, "if use_ai is None:", "    if decision is None:", [
    "use_ai = bool(os.getenv", "decision = classify_with_ai(", "except Exception as exc", "AI unavailable"])
c4, *_ = code(R, "def classify_with_rules", 'reason=f"Matched {cat} keywords."', [
    "score = sum(len(w.split())", "if not scores:", "ranked = sorted(", "confidence = round("])
c5, *_ = code(R, "if decision.confidence < CONFIDENCE_THRESHOLD", "    return decision", [
    "if decision.confidence < CONFIDENCE_THRESHOLD", "decision.needs_human = True"])
c6, *_ = code(C, "def deliver(room", "    return ref, info", [
    'if decision["department"] == "it":', "send_to_playbook(", "send_alert(", "eta_minutes"])

ln_threshold = L(R, "CONFIDENCE_THRESHOLD = float")
ln_terms = L(R, "EMERGENCY_TERMS = [")
ln_playbook = L(C, "def send_to_playbook")

QA = [
    ("Why check for emergencies before the AI?",
     "Because a fire or a medical emergency can't wait for an API call, and it can't depend on a model getting it right. "
     "The emergency check is a plain word list in English and Spanish. It runs first, it's instant, and it works even if the AI is down."),
    ("What happens if the AI is down or there's no API key?",
     "The call is wrapped in try/except. If it fails for any reason (network, quota, bad JSON), InTell falls back to the keyword rules "
     "and notes \"AI unavailable\" in the reason, so staff can see it. The guest still gets an answer."),
    ("How do you know it routes correctly?",
     "eval.py runs the router over 43 labeled guest messages in English and Spanish and prints accuracy per department and how many emergencies were caught. "
     "Rules mode gets 43/43 and 4/4 today, but I tuned the keywords on that same set, so the honest next step is a fresh held-out set and a side-by-side of rules vs AI."),
    ("What does it get wrong?",
     "A message with two problems, like \"the AC is broken and the TV remote is dead too\", goes to whichever team has more matching words (IT here, at 72% confidence). "
     "The fix would be splitting a message into separate requests, which the AI prompt could do."),
    ("How would this connect to a real hotel?",
     "Each department is a connector function. IT already posts to Playbook's API. For a real property you'd add connectors for the work-order system engineering uses, "
     "the PMS for room and guest lookups, and Teams or Slack for alerts. InTell sits on top of those systems; nothing gets replaced."),
    ("What about guest privacy?",
     "The demo uses sample data only. In production, the guest's message and room number are all InTell needs. Guest names stay optional, "
     "data stays in the hotel's own database, and the AI call can run through a provider agreement that doesn't train on the data, or be switched off for rules-only mode."),
]

qa_html = "".join(
    f'<details><summary><span class="qn">Q{i}</span>{html.escape(q)}</summary><p>{html.escape(a)}</p></details>'
    for i, (q, a) in enumerate(QA, 1))

SECTIONS = [
    ("arrive", "Step 1", "A guest sends a message", "One API call does the whole job.", c1,
     """<ul class="notes">
<li><b><code>route()</code></b> decides where the message goes. Everything in steps 2 to 5 happens inside it.</li>
<li><b><code>connectors.deliver()</code></b> hands the request to the right team's system and returns a ticket number.</li>
<li><b><code>store.save_request()</code></b> saves it so the staff console can show it.</li>
<li>The response carries a <b>reply for the guest</b>, written in their language.</li></ul>"""),
    ("emergency", "Step 2", "Check for emergencies first", "Before any AI, a plain word list catches danger.", c2,
     f"""<ul class="notes">
<li><b><code>check_emergency()</code></b> looks for phrases like fire, smoke, flood, "can't breathe", humo or "no puede respirar" (list on line {ln_terms}).</li>
<li>Text is lowercased and accents are removed first, so <i>Inundación</i> still matches <i>inundacion</i>.</li>
<li>If it matches, routing stops: urgency is <b>emergency</b>, a person is flagged, and an alert goes out in step 6.</li></ul>
<p class="tip">Words are matched as whole words, so "help me print" no longer counts as an emergency. That was a real bug the tests caught.</p>"""),
    ("ai", "Step 3", "Ask the AI where it goes", "A short prompt describes each department and asks for JSON back.", c3 + "<div style=height:16px></div>" + c3b,
     """<ul class="notes">
<li>The prompt lists what each department handles, the urgency levels, and the exact JSON shape to return.</li>
<li>The AI only runs when an <code>ANTHROPIC_API_KEY</code> is set.</li>
<li>If the call fails for any reason, the <b>keyword rules</b> in step 4 take over and the reason says "AI unavailable".</li></ul>"""),
    ("rules", "Step 4", "Or score keywords", "The backup router: count matching words per team.", c4,
     """<div class="ex"><p class="exh">Example</p><p class="in">"Room is too hot, AC not working, urgent"</p>
<table><thead><tr><th>Team · category</th><th>Words found</th><th class="r">Score</th></tr></thead><tbody>
<tr class="win"><td>Engineering · hvac</td><td>“ac” +1, “too hot” +2 (two-word phrases count double)</td><td class="r">3</td></tr>
<tr><td>Any other team</td><td>no matches</td><td class="r">0</td></tr></tbody></table>
<p class="arrow" style="margin-top:10px">Confidence = 0.5 + 0.45 × (3 ÷ 3) = <b>0.95</b>. "urgent" sets urgency to <b>high</b>.</p></div>"""),
    ("gate", "Step 5", "Not sure? Ask a person", "The confidence gate.", c5,
     f"""<ul class="notes">
<li>If confidence is under <b>0.6</b> (set on line {ln_threshold}, changeable with an environment variable), the request is marked for the front desk to confirm.</li>
<li>Messages with no known words at all (like "hi, quick question") go straight to the front desk.</li></ul>"""),
    ("deliver", "Step 6", "Deliver it to the team's own system", "Connectors, not replacements.", c6,
     f"""<ul class="notes">
<li><b>IT requests become Playbook tickets</b> (<code>send_to_playbook</code>, line {ln_playbook}). If Playbook is unreachable, the ticket is held for retry instead of lost.</li>
<li>Other teams get the request on their queue. In a real hotel these would be the work-order tool, PMS or Teams.</li>
<li>Emergencies also fire an <b>alert webhook</b> (Slack or Teams).</li></ul>"""),
]

sec_html = "".join(
    f'<section class="band sec" id="{sid}"><div class="wrap"><p class="kick">{k}</p><h2>{t}</h2>'
    f'<p class="lede">{lede}</p>{c}{notes}</div></section>'
    for sid, k, t, lede, c, notes in SECTIONS)

flow = '<span class="ar" aria-hidden="true">→</span>'.join(
    f'<a class="st" href="#{sid}"><b>{t}</b><span>{s}</span></a>' for sid, t, s in [
        ("arrive", "Message", "POST /api/requests"), ("emergency", "Emergency?", "check_emergency()"),
        ("ai", "AI", "classify_with_ai()"), ("rules", "Rules", "classify_with_rules()"),
        ("gate", "Confident?", "≥ 0.6"), ("deliver", "Deliver", "deliver()")])
nav = "".join(f'<a href="#{sid}">{i}. {t}</a>' for i, (sid, _, t, *_r) in enumerate(SECTIONS, 1))

PAGE = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>How InTell Works</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@400;500&family=Jost:wght@300;400;500&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
<style>
/* VOICE: a patient explainer, calm, one idea at a time
   IDEA: an annotated field manual: real code, plain English beside it
   PICTURE: the six-step flow strip, then each step's real code with highlighted lines
   COLOUR and TYPE: InTell's lacquer teal and champagne, stone white; Cormorant Garamond + Jost + JetBrains Mono
   LAYOUT: one reading column, sticky section links, code full column width */
:root{{color-scheme:light dark;--lac:#0e2a2c;--champ:#cdb38a;--champ2:#e7d8bd;
  --bg:light-dark(#ffffff,#0b1718);--sub:light-dark(#f3f2ef,#102022);--ink:light-dark(#16191b,#e9ecea);--mute:light-dark(#5f666a,#97a7a8);
  --line:light-dark(#e2dfd8,#22393a);--teal:light-dark(#0e5a5e,#7cc5c9);--tealbg:light-dark(#e6f0f0,#123234);
  --codebg:#0c2224;--codeink:#e3ece9;--hl:rgba(205,179,138,.16);--amb:light-dark(#9a6b12,#e6c27a);--ambbg:light-dark(#f8efdc,#2c2410)}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:300 17px/1.65 Jost,system-ui,sans-serif;overflow-x:clip}}
b{{font-weight:500}}
.band{{padding:clamp(28px,4vw,56px) max(5vw,16px)}}
.wrap{{max-width:900px;margin:0 auto}}
header.band{{background:var(--lac);color:#f4efe6}}
h1{{font:400 clamp(34px,5vw,52px)/1.05 "Cormorant Garamond",Georgia,serif;margin:0 0 12px;text-wrap:balance;color:#fff}}
h2{{font:400 clamp(28px,3.4vw,38px)/1.1 "Cormorant Garamond",Georgia,serif;margin:0 0 6px}}
.kick{{margin:0 0 4px;font-size:14px;font-weight:500;color:var(--teal)}}
header .kick{{color:var(--champ2)}}
.intro{{max-width:65ch;margin:0 0 22px;color:#c9d3d1}}
.lede{{color:var(--mute);margin:0 0 18px;max-width:65ch}}
.flow{{display:flex;flex-wrap:wrap;align-items:center;gap:8px}}
.flow .st{{display:grid;text-decoration:none;color:#f4efe6;border:1px solid rgba(205,179,138,.55);border-radius:12px;padding:9px 14px;min-height:44px}}
.flow .st:hover{{background:rgba(205,179,138,.12)}}.flow .st b{{font-size:16px}}.flow .st span{{font:12.5px 'JetBrains Mono',monospace;color:var(--champ2)}}
.flow .ar{{color:var(--champ);font-size:20px}}
nav.scroll{{display:flex;gap:6px;overflow-x:auto;padding:10px max(5vw,16px);border-bottom:1px solid var(--line);background:var(--bg)}}
nav.scroll a{{flex:none;font-size:14px;color:var(--ink);text-decoration:none;border:1px solid var(--line);border-radius:99px;padding:8px 13px}}
nav.scroll a:hover{{border-color:var(--teal);color:var(--teal)}}
@media(min-width:900px){{nav.scroll{{position:sticky;top:0;z-index:5}}}}
html{{scroll-padding-top:72px}}
.sec+.sec{{border-top:1px solid var(--line)}}
.cap{{font:12.5px 'JetBrains Mono',monospace;color:var(--mute);margin:0 0 6px}}
pre.code{{background:var(--codebg);color:var(--codeink);border-radius:12px;padding:14px 0;margin:0;overflow-x:auto;font:13.5px/1.65 'JetBrains Mono',ui-monospace,monospace}}
pre.code span{{display:block;padding:0 16px 0 0;white-space:pre}}
pre.code i{{display:inline-block;width:3.4em;text-align:right;padding-right:1em;color:#5f7b7a;font-style:normal;user-select:none}}
pre.code span.hl{{background:var(--hl);box-shadow:inset 4px 0 0 var(--champ)}}
pre.code span.hl i{{color:var(--champ2)}}
.notes{{margin:14px 0 0;padding-left:20px}}.notes li{{margin:6px 0}}
code{{font:0.88em 'JetBrains Mono',monospace;background:var(--sub);border:1px solid var(--line);border-radius:5px;padding:0 4px;overflow-wrap:anywhere}}
.ex{{margin-top:16px;background:var(--tealbg);border-radius:12px;padding:16px 18px}}
.exh{{margin:0 0 8px;font-weight:500}}.in{{margin:0 0 10px;font-style:italic}}.arrow{{margin:6px 0 0;color:var(--mute);font-size:15px}}
table{{width:100%;border-collapse:collapse;font-size:15px;background:var(--bg);border-radius:8px;overflow:hidden}}
th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}}th{{font-size:13px;color:var(--mute);font-weight:400}}
.r{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}tr.win td{{font-weight:500}}tr.win td.r{{color:var(--teal)}}
.tip{{margin:14px 0 0;background:var(--ambbg);border-left:4px solid var(--amb);padding:10px 12px;border-radius:0 8px 8px 0;font-size:15px}}
.score{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:8px 0 14px}}
@media(max-width:600px){{.score{{grid-template-columns:minmax(0,1fr)}}}}
.score div{{background:var(--sub);border-radius:12px;padding:14px 16px}}
.score b{{display:block;font:400 34px/1 "Cormorant Garamond",serif;color:var(--teal)}}.score span{{font-size:14px;color:var(--mute)}}
#faq{{background:var(--sub)}}
details{{background:var(--bg);border:1px solid var(--line);border-radius:12px;margin:10px 0}}
summary{{cursor:pointer;padding:14px 16px;font-weight:500;list-style:none;display:flex;gap:10px;align-items:baseline;min-height:44px}}
summary::-webkit-details-marker{{display:none}}
.qn{{font:500 13px 'JetBrains Mono',monospace;color:var(--teal);flex:none}}
details p{{margin:0;padding:0 16px 16px 52px}}
.pitch{{margin-top:22px;background:var(--lac);color:#f4efe6;border-radius:14px;padding:20px 22px}}
.pitch p{{margin:0}}.pitch .h{{font:400 24px/1.2 "Cormorant Garamond",serif;margin-bottom:6px;color:var(--champ2)}}
.back{{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;padding:10px max(5vw,16px);background:#081a1b;color:#f4efe6;font-size:14px}}
.back a{{color:var(--champ2);font-weight:400;text-decoration:none}}
footer{{font-size:13px;color:var(--mute)}}
:focus-visible{{outline:2px solid var(--champ);outline-offset:2px}}
@media(max-width:600px){{table{{font-size:13px}}details p{{padding-left:16px}}pre.code{{font-size:12.5px}}}}
</style></head><body>
<div class="back"><a href="./">← Back to the InTell demo</a><span>Built by Kevin Delacruz · <a href="https://github.com/centerdata27/intell-guest-requests">Source on GitHub</a></span></div>
<header class="band"><div class="wrap">
<p class="kick">InTell · how it works</p>
<h1>How InTell routes a guest request, line by line</h1>
<p class="intro">Every message a guest sends goes through the same six steps. Each section shows the real Python from the <code style="background:transparent;border-color:rgba(205,179,138,.4);color:#e7d8bd">backend/</code> folder with the important lines highlighted, then explains it in plain English.</p>
<div class="flow" role="list">{flow}</div>
</div></header>
<nav class="scroll" aria-label="Sections">{nav}<a href="#measure">7. Measure it</a><a href="#faq">Common questions</a></nav>
{sec_html}
<section class="band sec" id="measure"><div class="wrap"><p class="kick">Step 7</p><h2>Measure it</h2>
<p class="lede"><code>eval.py</code> runs the router over labeled guest messages and reports how often it was right.</p>
<div class="score"><div><b>43 / 43</b><span>sample messages routed correctly</span></div><div><b>4 / 4</b><span>emergencies caught, English and Spanish</span></div><div><b>14</b><span>automated tests passing</span></div></div>
<p class="tip">Honest caveat: the keyword rules were tuned on this same set, so these numbers are a smoke test. The next step is a fresh held-out set and a rules vs AI comparison.</p>
</div></section>
<section class="band" id="faq"><div class="wrap"><p class="kick">FAQ</p><h2>Common questions</h2>
{qa_html}
<div class="pitch"><p class="h">InTell in 30 seconds</p><p>Guests type any request in their own words. InTell checks for emergencies first, uses AI (with a keyword backup) to pick the right department, asks a person when it isn't sure, and drops the request into the system that team already uses, like Playbook for IT. Then it replies to the guest in their language.</p></div>
</div></section>
<footer class="band"><div class="wrap">InTell is a portfolio project. The Halcyon is a made-up hotel and all requests are sample data.</div></footer>
</body></html>"""

with open(os.path.join(ROOT, "how-it-works.html"), "w", encoding="utf-8") as f:
    f.write(PAGE)
print("wrote how-it-works.html")
