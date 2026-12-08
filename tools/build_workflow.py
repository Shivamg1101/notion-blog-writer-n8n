# Generates the n8n "Blog Writer" workflow as importable JSON.
# Edit this file, then run:  py -3 -I tools/build_workflow.py  (or: python tools/build_workflow.py)
import json, os, re, uuid

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "workflows")
NS = uuid.UUID("3e8a1f52-9c47-4b0d-a6e2-5f1c0d7b8a93")

def hdr(name, cid):
    return {"httpHeaderAuth": {"id": cid, "name": name}}
CRED_GEMINI = hdr("AI Shorts Gemini", "aiShortsGemini")      # same Gemini key as AI Shorts
CRED_INGEST = hdr("Blog Ingest Token", "blogIngestToken")    # Authorization: Bearer <POST_INGEST_TOKEN>
CRED_NOTION = {"notionApi": {"id": "blogNotion", "name": "Notion account"}}

CFG = "$('Config').first().json.cfg"
BRIEF = "$('Pick Brief').first().json"
NOTION_VERSION = "2022-06-28"

# ---------------------------------------------------------------- JS snippets
CONFIG_JS = r"""// ======================= EDIT THESE SETTINGS =======================
const cfg = {
  SITE_URL: 'https://shivamg.in',                        // Drafts are sent to SITE_URL/api/posts
  NOTION_DB_ID: 'SET_ME',                                // The "Blog Briefs" database ID (see README)
  GEMINI_MODEL: 'gemini-3.8-flash',                      // Free-tier model that writes the post
  GEMINI_FALLBACK_MODEL: 'gemini-3.5-flash-lite',        // Tried when the main model fails (quota, overload)
  MIN_WORDS_TECHNICAL: 600,                              // Shorter posts are rejected, not filed
  MIN_WORDS_PERSONAL: 300,
  AUTHOR: 'Shivam Gupta, an automation and AI engineer who builds production n8n workflows, RAG systems and AI agents',
  // Tags the site already uses. The site picks the Pexels cover from the tags, and these map to good photos.
  PREFERRED_TAGS: ['ai', 'llm', 'agents', 'rag', 'retrieval augmented generation', 'embeddings', 'chunking',
    'n8n', 'automation', 'workflow', 'devops', 'reliability', 'infrastructure', 'system design', 'architecture',
    'engineering', 'security', 'open source', 'career', 'job application', 'interviews', 'work', 'management',
    'leadership', 'colleagues', 'rejection', 'creators', 'publishing', 'personal projects', 'learning', 'life',
    'reflections', 'video', 'travel', 'mountains'],
};
// ===================================================================
if (!cfg.NOTION_DB_ID || cfg.NOTION_DB_ID === 'SET_ME') throw new Error('Set NOTION_DB_ID in the Config node to your Blog Briefs database ID.');
return [{ json: { cfg } }];
"""

PICK_BRIEF_JS = r"""// Takes the oldest Ready brief from the Notion query. No Ready brief = the run ends here quietly.
const page = ($input.first().json.results || [])[0];
if (!page) return [];

const p = page.properties || {};
const text = prop => ((prop && (prop.title || prop.rich_text)) || []).map(t => t.plain_text || '').join('').trim();
const file = ((p.Cover && p.Cover.files) || [])[0];
const coverUrl = file ? ((file.file && file.file.url) || (file.external && file.external.url) || '') : '';

return [{ json: {
  pageId: page.id,
  pageUrl: page.url,
  topic: text(p.Topic),
  description: text(p.Description),
  style: (p.Style && p.Style.select && p.Style.select.name) || 'Technical',
  coverUrl,
} }];
"""

BUILD_PROMPT_JS = r"""// Builds the Gemini request: shared rules + the voice for the chosen Style.
const cfg = $('Config').first().json.cfg;
const b = $('Pick Brief').first().json;
if (!b.topic) throw new Error('The brief has no Topic. Add one and set Status to Ready again.');

const common = [
  'You write blog posts for ' + cfg.SITE_URL.replace(/^https?:\/\//, '').replace(/\/+$/, '') + ', the portfolio of ' + cfg.AUTHOR + '.',
  'Write only from the brief. Never invent facts about the author: no made-up employers, people, dates, places, numbers, quotes or results. If the brief lacks a detail, write around it.',
  'Keep every link from the brief as a markdown link.',
  'Markdown rules (the site renders only this subset): paragraphs, ## and ### headings, "- " or "1. " lists, fenced code blocks with a language, > blockquotes, **bold**, *italic*, `inline code`, [links](https://...).',
  'Never use a # H1 heading (the page already shows the title), images, tables, HTML or footnotes. Do not repeat the title at the start of the body.',
  'No emojis. No em dashes. No filler such as "In conclusion", "In today\'s fast-paced world", "delve", "game-changer", "unlock", "leverage" or "landscape".',
  'Return JSON with: title (at most 90 characters, sentence case, no trailing period, no clickbait), excerpt (one sentence, at most 200 characters, says what the reader gets), tags (3 to 5, lowercase, no hyphens or #), body (the markdown post).',
  'For tags, prefer these when they fit: ' + cfg.PREFERRED_TAGS.join(', ') + '. Put the most important tag first.',
];

const voices = {
  Technical: [
    'Style: Technical. Engineering voice for people who run production systems.',
    'Open with the concrete problem or failure in the first paragraph. No warm-up.',
    'Length 1000 to 1500 words. Use 4 to 6 ## headings, each stating a claim rather than a label (for example "Overlap prevents boundary loss", not "Overlap").',
    'Paragraphs of 3 to 6 sentences. Explain trade-offs and failure modes, and say when the advice does not apply.',
    'Use a code block or numbered list only where it genuinely helps.',
    'Impersonal and analytical. Use first person only when the brief describes the author\'s own system. British spelling.',
    'No invented benchmarks, metrics or quotes. Give numbers only if they are in the brief or are widely known defaults, and present defaults as starting points.',
    'End with the limits or caveats of the advice, not a summary.',
  ],
  Personal: [
    'Style: Personal. Plain first-person story, written as the author.',
    'Length 450 to 900 words. Short sentences and short paragraphs (1 to 4 sentences). One-line paragraphs for key moments are fine.',
    'Open in the middle of a moment from the brief, not with background.',
    'No headings unless the post is long enough to need two or three. No lists unless the brief is list-shaped.',
    'Candid and simple, like the author talking to a friend. No motivational cliches and no LinkedIn tone.',
    'Use only the events, people and feelings in the brief. Leave names out unless the brief gives them.',
    'End on one honest closing line or reflection, not a lecture.',
  ],
};
const style = voices[b.style] ? b.style : 'Technical';

const user = 'Topic: ' + b.topic + '\n\nBrief:\n' + (b.description || '(no description, work from the topic only)') + '\n\nWrite the post now.';

const body = {
  systemInstruction: { parts: [{ text: common.concat(voices[style]).join('\n') }] },
  contents: [{ role: 'user', parts: [{ text: user }] }],
  generationConfig: {
    responseMimeType: 'application/json',
    responseSchema: {
      type: 'OBJECT',
      properties: {
        title: { type: 'STRING' },
        excerpt: { type: 'STRING' },
        tags: { type: 'ARRAY', items: { type: 'STRING' } },
        body: { type: 'STRING' },
      },
      required: ['title', 'excerpt', 'tags', 'body'],
      propertyOrdering: ['title', 'excerpt', 'tags', 'body'],
    },
  },
};
return [{ json: { style, body } }];
"""

GEMINI_FN = r"""function geminiJson(resp) {
  const c = resp && resp.candidates && resp.candidates[0];
  const parts = (c && c.content && c.content.parts) || [];
  const txt = parts.map(p => p.text || '').join('').trim();
  try {
    return JSON.parse(txt);
  } catch (e) {
    const m = txt.match(/\{[\s\S]*\}/);
    if (m) return JSON.parse(m[0]);
    const why = c && c.finishReason ? ' (finishReason: ' + c.finishReason + ')' : '';
    throw new Error('Gemini did not return JSON' + why + '. Got: ' + (txt || JSON.stringify(resp)).slice(0, 300));
  }
}
"""

CHECK_POST_JS = GEMINI_FN + r"""
// Cleans the post and refuses anything the site would reject or that is clearly too thin.
const cfg = $('Config').first().json.cfg;
const b = $('Pick Brief').first().json;
const style = $('Build Prompt').first().json.style;
const model = $prevNode.name === 'Gemini Write (Lite)' ? cfg.GEMINI_FALLBACK_MODEL : cfg.GEMINI_MODEL;
const r = geminiJson($input.first().json);

const title = String(r.title || '').replace(/\s+/g, ' ').trim().replace(/\.$/, '');
let body = String(r.body || '').replace(/\r\n/g, '\n').trim();
body = body.replace(/^#\s+.*\n+/, '');                       // the page shows the title itself
const excerpt = String(r.excerpt || '').replace(/\s+/g, ' ').trim().slice(0, 300);
const tags = [...new Set((Array.isArray(r.tags) ? r.tags : [])
  .map(t => String(t).toLowerCase().replace(/[-_#]+/g, ' ').replace(/\s+/g, ' ').trim())
  .filter(Boolean))].slice(0, 5);

const words = body.split(/\s+/).filter(Boolean).length;
const min = style === 'Personal' ? cfg.MIN_WORDS_PERSONAL : cfg.MIN_WORDS_TECHNICAL;
if (!title) throw new Error('Gemini returned no title');
if (words < min) throw new Error('Post too short: ' + words + ' words (minimum ' + min + ' for ' + style + ')');
if (body.length > 60000) throw new Error('Post too long: ' + body.length + ' characters (the site accepts 60,000)');

const payload = { title: title.slice(0, 200), excerpt, body, tags };
if (b.coverUrl) payload.cover_image_url = b.coverUrl;   // your Notion cover wins; otherwise the site picks one from Pexels
return [{ json: { payload, words, model } }];
"""

RESULT_NOTE_JS = r"""// Builds the note added to the Notion brief after the draft is filed.
const r = $input.first().json;                 // response from the site
const model = $('Check Post').first().json.model;
const when = new Date().toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' });
const cover = r.cover_source || (r.cover === false ? 'your Notion cover failed to upload, so no cover' : 'none');
const mail = r.notified ? 'yes' : 'NO (check RESEND_API_KEY in Vercel)';
const line = 'Draft created ' + when + ' · slug: ' + r.slug + ' · ' + r.words + ' words · cover: ' + cover +
  ' · email sent: ' + mail + ' · model: ' + model + ' · ';
const notion = { children: [{
  object: 'block', type: 'callout',
  callout: {
    icon: { type: 'emoji', emoji: r.notified ? '✅' : '⚠️' },
    color: r.notified ? 'green_background' : 'yellow_background',
    rich_text: [
      { type: 'text', text: { content: line } },
      { type: 'text', text: { content: 'Review and publish', link: { url: r.review_url } } },
    ],
  },
}] };
return [{ json: { notion } }];
"""

FAILURE_NOTE_JS = r"""// Turns whatever failed into a short note for the Notion brief.
const j = $input.first().json || {};
const e = j.error;
let msg = typeof e === 'string' ? e : (e && (e.message || e.description)) || JSON.stringify(j);
if (e && typeof e === 'object' && e.description && e.message && e.description !== e.message) msg = e.message + ' | ' + e.description;
const step = $prevNode.name;

let hint = '';
if (step === 'Send Draft' && /401/.test(msg)) hint = 'The token in the n8n credential "Blog Ingest Token" does not match POST_INGEST_TOKEN in Vercel.';
else if (step === 'Send Draft' && /503/.test(msg)) hint = 'The site says ingest is not configured: check POST_INGEST_TOKEN and SUPABASE_SERVICE_ROLE_KEY in Vercel.';
else if (step === 'Send Draft' && /timed? ?out|ECONNRESET|socket hang up/i.test(msg)) hint = 'The site may have saved the draft anyway. Check /admin/posts before setting Ready again.';
else if (/429|quota|RESOURCE_EXHAUSTED/i.test(msg)) hint = 'Gemini free quota is used up. Set Ready again later (daily quota resets at midnight Pacific time).';
else if (step.startsWith('Gemini')) hint = 'Both Gemini models failed. Check the model IDs in Config and the "AI Shorts Gemini" credential.';

const when = new Date().toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' });
const text = ('Failed ' + when + ' at "' + step + '": ' + msg + (hint ? '\n' + hint : '') +
  '\nFix the brief if needed, then set Status to Ready to retry.').slice(0, 1900);
const notion = { children: [{
  object: 'block', type: 'callout',
  callout: { icon: { type: 'emoji', emoji: '❌' }, color: 'red_background',
             rich_text: [{ type: 'text', text: { content: text } }] },
}] };
return [{ json: { notion } }];
"""

# ---------------------------------------------------------------- builders
class WF:
    def __init__(self, name):
        self.name = name
        self.nodes = []
        self.conns = {}

    def add(self, name, type_, ver, params, pos, **extra):
        assert all(n["name"] != name for n in self.nodes), "duplicate node " + name
        n = {"parameters": params, "id": str(uuid.uuid5(NS, self.name + "/" + name)), "name": name,
             "type": type_, "typeVersion": ver, "position": pos}
        n.update(extra)
        self.nodes.append(n)
        return name

    def link(self, a, b, out=0):
        m = self.conns.setdefault(a, {"main": []})["main"]
        while len(m) <= out:
            m.append([])
        m[out].append({"node": b, "type": "main", "index": 0})

    def code(self, name, js, pos, **extra):
        return self.add(name, "n8n-nodes-base.code", 2, {"jsCode": js}, pos, **extra)

    def http(self, name, pos, method, url, body_json, cred, headers=None, timeout=60000, **extra):
        p = {"method": method, "url": url}
        if "notionApi" in cred:
            p.update({"authentication": "predefinedCredentialType", "nodeCredentialType": "notionApi"})
        else:
            p.update({"authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth"})
        if headers:
            p["sendHeaders"] = True
            p["headerParameters"] = {"parameters": [{"name": k, "value": v} for k, v in headers]}
        p.update({"sendBody": True, "specifyBody": "json", "jsonBody": body_json, "options": {"timeout": timeout}})
        return self.add(name, "n8n-nodes-base.httpRequest", 4.2, p, pos, credentials=cred, **extra)

    def notion(self, name, pos, method, path, body_json, **extra):
        return self.http(name, pos, method, "=https://api.notion.com/v1/" + path, body_json, CRED_NOTION,
                         headers=[("Notion-Version", NOTION_VERSION)], timeout=30000, **extra)

    def sticky(self, name, content, pos, w, h, color=4):
        return self.add(name, "n8n-nodes-base.stickyNote", 1,
                        {"content": content, "height": h, "width": w, "color": color}, pos)

    def to_json(self, settings):
        return {"name": self.name, "nodes": self.nodes, "connections": self.conns, "active": False,
                "settings": settings, "pinData": {}, "tags": []}


ERR = {"onError": "continueErrorOutput"}
RETRY = {"retryOnFail": True, "maxTries": 3, "waitBetweenTries": 5000}
GEMINI_URL = "=https://generativelanguage.googleapis.com/v1beta/models/{{ " + CFG + ".%s }}:generateContent"
PAGE = "pages/{{ " + BRIEF + ".pageId }}"
CHILDREN = "blocks/{{ " + BRIEF + ".pageId }}/children"
def status(name):
    return json.dumps({"properties": {"Status": {"select": {"name": name}}}})

# ================================================================= workflow
w = WF("Blog Writer")

w.sticky("Note: Start", "## Blog Writer\nEvery 5 min: oldest **Ready** brief in Notion \"Blog Briefs\" "
         "→ Writing → Gemini writes the post → draft on shivamg.in (site adds the Pexels cover and emails you "
         "the review link) → **Done** + a note on the brief.\n\nErrors set **Failed** and add the error to the "
         "brief. Set it to Ready again to retry.\n\nSettings live in **Config**.",
         [-200, -260], 560, 220, 1)

w.add("Every 5 Minutes", "n8n-nodes-base.scheduleTrigger", 1.2,
      {"rule": {"interval": [{"field": "minutes", "minutesInterval": 5}]}}, [-200, 100])
w.code("Config", CONFIG_JS, [20, 100])
w.notion("Find Ready Brief", [240, 100], "POST", "databases/{{ " + CFG + ".NOTION_DB_ID }}/query",
         json.dumps({"filter": {"property": "Status", "select": {"equals": "Ready"}},
                     "sorts": [{"timestamp": "created_time", "direction": "ascending"}], "page_size": 1}))
w.code("Pick Brief", PICK_BRIEF_JS, [460, 100])
w.notion("Mark Writing", [680, 100], "PATCH", PAGE, status("Writing"))
w.code("Build Prompt", BUILD_PROMPT_JS, [900, 100], **ERR)
w.http("Gemini Write", [1120, 0], "POST", GEMINI_URL % "GEMINI_MODEL",
       "={{ JSON.stringify($json.body) }}", CRED_GEMINI, timeout=180000, **RETRY, **ERR)
w.http("Gemini Write (Lite)", [1340, 200], "POST", GEMINI_URL % "GEMINI_FALLBACK_MODEL",
       "={{ JSON.stringify($('Build Prompt').first().json.body) }}", CRED_GEMINI, timeout=180000,
       retryOnFail=True, maxTries=2, waitBetweenTries=5000, **ERR)
w.code("Check Post", CHECK_POST_JS, [1560, 0], **ERR)
# No retry here: if the site saved the draft but the reply was lost, a retry would file a duplicate.
w.http("Send Draft", [1780, 0], "POST", "={{ " + CFG + ".SITE_URL }}/api/posts",
       "={{ JSON.stringify($json.payload) }}", CRED_INGEST, timeout=120000, **ERR)
w.code("Result Note", RESULT_NOTE_JS, [2000, -100])
w.notion("Mark Done", [2220, -100], "PATCH", PAGE, status("Done"))
w.notion("Log Result", [2440, -100], "PATCH", CHILDREN, "={{ JSON.stringify($('Result Note').first().json.notion) }}")

w.code("Failure Note", FAILURE_NOTE_JS, [2000, 320])
w.notion("Mark Failed", [2220, 320], "PATCH", PAGE, status("Failed"))
w.notion("Log Failure", [2440, 320], "PATCH", CHILDREN, "={{ JSON.stringify($('Failure Note').first().json.notion) }}")

w.link("Every 5 Minutes", "Config")
w.link("Config", "Find Ready Brief")
w.link("Find Ready Brief", "Pick Brief")
w.link("Pick Brief", "Mark Writing")
w.link("Mark Writing", "Build Prompt")
w.link("Build Prompt", "Gemini Write"); w.link("Build Prompt", "Failure Note", 1)
w.link("Gemini Write", "Check Post"); w.link("Gemini Write", "Gemini Write (Lite)", 1)
w.link("Gemini Write (Lite)", "Check Post"); w.link("Gemini Write (Lite)", "Failure Note", 1)
w.link("Check Post", "Send Draft"); w.link("Check Post", "Failure Note", 1)
w.link("Send Draft", "Result Note"); w.link("Send Draft", "Failure Note", 1)
w.link("Result Note", "Mark Done")
w.link("Mark Done", "Log Result")
w.link("Failure Note", "Mark Failed")
w.link("Mark Failed", "Log Failure")

# Successful runs are not saved: the schedule fires 288 times a day and the note on the brief is the record.
# Failed runs and manual test runs are still saved.
main = w.to_json({"executionOrder": "v1", "timezone": "Asia/Kolkata", "saveManualExecutions": True,
                  "saveDataSuccessExecution": "none", "saveDataErrorExecution": "all",
                  "callerPolicy": "workflowsFromSameOwner"})

# ================================================================= checks
def check(wf):
    names = {n["name"] for n in wf["nodes"]}
    for src, c in wf["connections"].items():
        assert src in names, "unknown source " + src
        for outs in c["main"]:
            for t in outs:
                assert t["node"] in names, "unknown target " + t["node"]
    blob = json.dumps(wf, ensure_ascii=False)
    for ref in set(re.findall(r"\$\('([^']+)'\)", blob)):
        assert ref in names, "expression references missing node: " + ref
    incoming = {t["node"] for c in wf["connections"].values() for outs in c["main"] for t in outs}
    for n in wf["nodes"]:
        if n["type"] in ("n8n-nodes-base.stickyNote", "n8n-nodes-base.scheduleTrigger"):
            continue
        assert n["name"] in incoming, "orphan node " + n["name"]
    # a node with an error output must be wired on both outputs
    for n in wf["nodes"]:
        if n.get("onError") == "continueErrorOutput":
            outs = wf["connections"].get(n["name"], {"main": []})["main"]
            assert len(outs) == 2 and outs[0] and outs[1], "error output not wired on " + n["name"]
    for n in wf["nodes"]:
        js = n["parameters"].get("jsCode")
        if js:
            for a, b in ("()", "[]", "{}"):
                ca, cb = js.count(a), js.count(b)
                if ca != cb:
                    print("  note: %s has %d '%s' vs %d '%s' (may be inside strings)" % (n["name"], ca, a, cb, b))
    return len(wf["nodes"])

os.makedirs(OUT_DIR, exist_ok=True)
count = check(main)
path = os.path.join(OUT_DIR, "blog-writer.json")
with open(path, "w", encoding="utf-8") as f:
    json.dump(main, f, ensure_ascii=False, indent=2)
with open(path, encoding="utf-8") as f:
    json.load(f)
print("wrote", os.path.normpath(path), count, "nodes")
