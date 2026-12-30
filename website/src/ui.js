// Everything that works without 3D: personality samples, the feature search, the model picker, copy buttons.
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
export const bus = new EventTarget(); const tell = (n, d) => bus.dispatchEvent(new CustomEvent(n, { detail: d }));
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const timers = new WeakMap();
export function type(el, text) {        // letters appear as if he's saying them; the full text is there for screen readers
  clearInterval(timers.get(el)); if (still) { el.textContent = text; return; }
  el.setAttribute('aria-label', text); let i = 0; el.textContent = '';
  timers.set(el, setInterval(() => { i += 2; el.textContent = text.slice(0, i); if (i >= text.length) clearInterval(timers.get(el)); }, 26)); tell('speak', Math.min(3.2, text.length * 0.026 + 0.6));
}
const press = (group, b) => $$('button', group).forEach(x => x.setAttribute('aria-pressed', String(x === b)));

const MOODS = { jarvis: 'It holds forty-one icons, sir. I would call it a collection.', normal: 'Yes. There are 41 icons on it.', helpful: 'Yes, 41 icons. Next step: I can sort them into folders for you.', kind: 'A little, but that just means you’ve been busy. Want a hand?', polite: 'I’m afraid it is, sir. May I tidy it for you?', toxic: 'ur desktop is my apartment now, deal with it' };
$('#moods').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { press(e.currentTarget, b); type($('#mood-out'), MOODS[b.dataset.m]); } });

export const WHO = [
  ['Scholar', 'Looks after school. Reads new assignments, works out the real due dates and keeps your task list.', '“What’s due this week?”'],
  ['Forge', 'Makes the files. Presentations, documents, revision sheets, spreadsheets and small games.', '“Make a revision sheet for quadratics.”'],
  ['Herald', 'Handles messages and email. He’s the only one with the tools to send them, and he checks with you unless you asked for it.', '“Has Sam replied on WhatsApp?”'],
  ['Operator', 'Runs the laptop and your phone. Apps, windows, files, music and settings.', '“Notepad on the left, Chrome on the right.”'],
  ['Scout', 'Does the research. Searches the web before answering, and tells you where it came from.', '“Search for the newest Python version.”'],
];
export function showWho(i) { const [n, d, s] = WHO[i], w = $('#who'); press($('#team-pick'), $$('#team-pick button')[i]); w.innerHTML = `<h3>${n}</h3><p>${d}</p><p class="say1">${s}</p>`; }
$('#team-pick').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { showWho(+b.dataset.t); tell('pick', +b.dataset.t); } });

const BLOCK = [['“Let me open YouTube, I’m bored.”', 'Blocked. Bored isn’t a reason.'], ['“Just one song on Spotify?”', 'It’s on your block list. Twenty-six minutes to go.'], ['“Open Steam. Quick look.”', 'A quick look is how it starts. Blocked.'], ['“One round of Rocket League.”', 'Finish chemistry first. Then I’ll start it for you.']];
export const block = i => { $('#block-q').textContent = BLOCK[i][0]; type($('#block-a'), BLOCK[i][1]); };

const items = $$('#list li'), q = $('#q'); let tag = '';
const filter = () => { const w = q.value.trim().toLowerCase(); let n = 0; items.forEach(li => { const ok = (!tag || li.dataset.g === tag) && (!w || (li.textContent + ' ' + li.dataset.s).toLowerCase().includes(w)); li.hidden = !ok; n += ok; }); $('#none').hidden = n > 0; $('#list').hidden = !n; const f = items.find(li => !li.hidden); if (f && (w || tag)) say(f); tell('resize'); };
const say = li => { items.forEach(x => x.classList.toggle('on', x === li)); const t = `“${li.dataset.s}”`; if ($('#say').getAttribute('aria-label') !== t) type($('#say'), t); };
q.addEventListener('input', filter); $('#tags').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { tag = b.dataset.g; press(e.currentTarget, b); filter(); } });
items.forEach(li => { li.addEventListener('pointerenter', () => say(li)); li.addEventListener('click', () => say(li)); });

const PCS = [['qwen2.5:3b', 'Small and light, for 8 to 16 GB of memory. About 2 GB.'], ['qwen2.5:7b', 'Fast, and good at using his tools. About 4.7 GB.'], ['qwen3.5:9b', 'Smarter and a little slower, with 16 GB of memory. About 6.6 GB.']];
$('#pcs').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; press(e.currentTarget, b); const p = PCS[+b.dataset.p];
  $('#pick').innerHTML = p ? `<h3>${p[0]}</h3><p>${p[1]}</p><div class="code"><code>ollama pull ${p[0]}</code><button data-copy>Copy</button></div><p class="small">Then choose Ollama in Settings, AI model.</p>`
    : '<h3>OpenRouter</h3><p>It has free models, with about 50 requests a day. Make a key, then paste it in Settings, AI model.</p><p class="acts"><a class="btn quiet" href="https://openrouter.ai/keys">Get a key</a></p><p class="small">Gemini, Claude, ChatGPT and others work too. Check each one’s age limit and price.</p>'; });
document.addEventListener('click', async e => { const b = e.target.closest('[data-copy]'); if (!b) return; let ok = true; try { await navigator.clipboard.writeText(b.previousElementSibling.textContent); } catch { ok = false; } b.textContent = ok ? 'Copied' : 'Select it'; b.classList.toggle('ok', ok); setTimeout(() => { b.textContent = 'Copy'; b.classList.remove('ok'); }, 1600); });
document.addEventListener('pointermove', e => { const b = e.target.closest?.('.btn'); if (b) { const r = b.getBoundingClientRect(); b.style.setProperty('--x', `${e.clientX - r.left}px`); b.style.setProperty('--y', `${e.clientY - r.top}px`); } }, { passive: true });
let last = 0; const head = $('header'); addEventListener('scroll', () => { const y = scrollY; head.classList.toggle('away', y > last && y > 300); head.classList.toggle('solid', y > 60); last = y; }, { passive: true });
