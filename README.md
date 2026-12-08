# Blog Writer: Notion brief → Gemini → blog draft (n8n)

An n8n workflow that turns a short brief in Notion into a full blog draft on your website, using Google Gemini's free tier.

1. In a Notion database called **Blog Briefs**, write a **Topic** and a **Description**.
2. Pick a **Style**: Technical or Personal. If you leave it empty, it uses Technical.
3. Optionally attach a **Cover** image.
4. Set **Status** to **Ready**.

Within 5 minutes:

- The brief changes to **Writing**.
- Gemini writes the post in the voice you picked.
- The post is sent to your website's draft endpoint and saved as an **unpublished draft**.
- The brief changes to **Done**, and a green note on the brief shows the slug, the word count, the cover used, whether the approval email was sent, and a review link.

If something goes wrong, the brief changes to **Failed** and a red note shows the error and what to do about it. Fix the brief if needed, then set it to **Ready** again to retry.

Nothing is ever published automatically. You review the draft on your site and publish it yourself.

I use it for my own site, shivamg.in. There, the website (not n8n) also picks a Pexels cover photo and emails me a "Draft ready" message through Resend, with a button that opens the admin page.

---

## Before you start

You need:

- A running **n8n** (self-hosted or n8n Cloud). For a free self-hosted setup on Oracle Cloud, see the "Before you start" section of [ai-shorts-n8n](https://github.com/Shivamg1101/ai-shorts-n8n).
- A **Notion** account.
- A free **Gemini API key** from <https://aistudio.google.com/apikey>.
- A **website with a draft endpoint**. See Step 1.

Get the files on your PC:

```bash
git clone https://github.com/Shivamg1101/notion-blog-writer-n8n.git
cd notion-blog-writer-n8n
```

Or use **Code → Download ZIP** on GitHub and unzip it.

---

## What's in this repo

| Path | What it is |
|---|---|
| `workflows/blog-writer.json` | The workflow. Import this into n8n. |
| `tools/build_workflow.py` | Generates the JSON. To make a lasting change, edit this file, then run `python tools/build_workflow.py` (on Windows: `py -3 tools/build_workflow.py`) from the repo folder. Don't hand-edit the JSON. |

---

## Step 1: Your website's draft endpoint

The workflow sends each post to `SITE_URL/api/posts`. Your site must provide that endpoint.

**Request** (sent by n8n):

```http
POST /api/posts
Authorization: Bearer <your secret token>
Content-Type: application/json

{
  "title": "Post title",
  "excerpt": "One sentence, up to 300 characters.",
  "body": "The post in Markdown.",
  "tags": ["n8n", "automation", "ai"],
  "cover_image_url": "https://..."
}
```

- `tags` holds up to 5 lowercase tags.
- `cover_image_url` is sent only when the brief has a Cover attached.

**What the endpoint must do:**

- Reject a wrong or missing token with **401**.
- Save the post as an **unpublished draft**. It must never publish.
- Reply with JSON (any 2xx status) containing:

| Field | Meaning |
|---|---|
| `slug` | The draft's URL slug |
| `words` | Word count |
| `cover_source` | Where the cover came from, for example `notion` or `pexels`. Empty if there is no cover. |
| `notified` | `true` if your site sent you an approval email |
| `review_url` | Link to the page where you review and publish the draft |

Optionally, the endpoint can pick a cover photo and email you, as my site does.

**Create the token** (64 random hex characters):

- PowerShell:
  ```powershell
  $b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); ($b | ForEach-Object { $_.ToString('x2') }) -join ''
  ```
- macOS / Linux / Git Bash: `openssl rand -hex 32`

Store the token in your site's environment variables. Mine is `POST_INGEST_TOKEN` on Vercel. Redeploy so the site picks it up. Keep the token private.

**Test the token.** This sends an empty post, so it creates nothing:

```powershell
$t = "paste-the-64-char-token-here"
curl.exe -s -X POST https://your-site.com/api/posts -H "Authorization: Bearer $t" -H "Content-Type: application/json" -d "{}"
```

- A "title and body are required"-style error (400) means the token works.
- **401** means the token doesn't match, or the redeploy hasn't finished yet.

---

## Step 2: Create the Notion database

Create a full-page database named **Blog Briefs** with these properties. The names must match exactly.

| Property | Type | Options |
|---|---|---|
| `Topic` | Title | |
| `Description` | Text | |
| `Style` | Select | `Technical`, `Personal` |
| `Status` | **Select** (not Notion's built-in "Status" type) | `Draft`, `Ready`, `Writing`, `Done`, `Failed` |
| `Cover` | Files & media | Optional |

Use **Draft** while you are still writing a brief. The workflow only picks up **Ready**.

**Find the database ID.** Open the database as a full page and copy its link. The ID is the 32 characters before `?v=`:

```
https://www.notion.so/yourname/0123456789abcdef0123456789abcdef?v=...
                               └──────────── database ID ───────────┘
```

---

## Step 3: Connect Notion

1. Go to <https://www.notion.so/profile/integrations> and choose **New integration**:
   - Type: **Internal**, in your workspace.
   - Capabilities: Read content, Update content and Insert content.
2. Copy the **Internal Integration Secret**.
3. Open the **Blog Briefs** database. Use the ⋯ menu at the top right → **Connections** → connect your integration. Without this step, n8n cannot see the database.

---

## Step 4: Create the credentials in n8n

Go to n8n **Credentials → Create**:

| Credential name | Type | Value |
|---|---|---|
| `Notion account` | Notion API | The Internal Integration Secret from Step 3 |
| `Blog Ingest Token` | Header Auth | Name `Authorization`, Value `Bearer <token from Step 1>` (the word Bearer, a space, then the token) |
| `AI Shorts Gemini` | Header Auth | Name `x-goog-api-key`, Value your Gemini API key |

The Gemini credential has that name because it is shared with my [AI Shorts](https://github.com/Shivamg1101/ai-shorts-n8n) workflow. If you already have one from AI Shorts, reuse it. Any name works as long as you select it in the Gemini nodes.

---

## Step 5: Import, configure and publish

1. In n8n, create a new workflow, open the ⋯ menu and choose **Import from File**. Pick `workflows/blog-writer.json`.
2. Open each node that shows a warning and select its credential:
   - Notion nodes (**Find Ready Brief**, **Mark …**, **Log …**): `Notion account`
   - **Gemini Write** and **Gemini Write (Lite)**: your Gemini credential
   - **Send Draft**: `Blog Ingest Token`
3. Open the **Config** node and set at least:
   - `SITE_URL`: your website, for example `https://your-site.com`
   - `NOTION_DB_ID`: the database ID from Step 2
   - `AUTHOR`: one line about you, which Gemini writes as
   - `PREFERRED_TAGS`: the tags your site already uses
4. Optional: to get an alert if the workflow itself crashes, open **Workflow settings → Error workflow** and choose your error workflow. If you run AI Shorts, its **AI Shorts - Error Alert** works.
5. **Save** and **Publish** the workflow. On older n8n versions this is the **Active** switch.

---

## Test it

1. Create a brief in Blog Briefs:
   - Topic: anything
   - Style: Personal
   - Description: a few real sentences
   - Status: **Ready**
2. Within 5 minutes it should go Writing → Done and show a green note.
3. Open the review link in the note and check the draft.
4. If it was only a test, delete the draft.

To run it immediately instead of waiting, open the workflow and click **Execute workflow**. Manual runs are always saved in the executions list.

---

## Settings (Config node)

| Setting | What it does |
|---|---|
| `SITE_URL` | Your website. Drafts go to `SITE_URL/api/posts`. |
| `NOTION_DB_ID` | The Blog Briefs database. While it is `SET_ME`, every run stops with an error telling you to set it. |
| `GEMINI_MODEL` | The model that writes the post. The default is `gemini-3.8-flash` (free tier). |
| `GEMINI_FALLBACK_MODEL` | Used when the main model fails, for example when the quota is used up or the model is overloaded. The default is `gemini-3.5-flash-lite`. |
| `MIN_WORDS_TECHNICAL` / `MIN_WORDS_PERSONAL` | A post shorter than this is rejected (Failed) instead of being filed. |
| `AUTHOR` | The one-line description of you that Gemini writes as. |
| `PREFERRED_TAGS` | The tags Gemini should choose from. My site picks the Pexels cover from the tags, so these give relevant covers. |

Edits in the n8n editor are lost if you re-import a regenerated JSON. To keep your values, set them in `tools/build_workflow.py` too.

The voice rules for each Style are in **Build Prompt**:

- **Technical**: impersonal and analytical, British spelling, about 1,000 to 1,500 words with a few `##` headings that state claims.
- **Personal**: plain first-person story, short paragraphs, about 450 to 900 words.
- **Both**: no emojis, no filler phrases, and nothing invented that is not in the brief.

The prompt allows only a simple Markdown subset, because that is what my site renders: headings, lists, code blocks, quotes, bold, italic and links. It allows no images, tables or HTML. If your site renders more, relax the rules in `tools/build_workflow.py`.

Times in the Notion note are India time (`Asia/Kolkata`). Change it in `tools/build_workflow.py` if you need another time zone.

---

## Good to know

- **One brief per run.** If you set five briefs to Ready, they are written one at a time, five minutes apart, oldest first. This keeps the workflow inside Gemini's free limits.
- **Stuck on Writing?** That happens only if n8n restarted in the middle of a run. Set the brief back to Ready.
- **Successful runs are not saved** in n8n's executions list, because the schedule runs 288 times a day. The note on each brief is the record. Failed runs are saved.
- **Send Draft never retries**, so a slow reply from your site cannot create a duplicate draft.
- **Privacy:** your briefs are sent to Google Gemini's free tier, and Google may use them to improve its products.
- **Before you commit an export from n8n,** set `NOTION_DB_ID` back to `SET_ME`. Better: change the generator and regenerate.

---

## Troubleshooting

| What you see | What to do |
|---|---|
| Every run fails with "Set NOTION_DB_ID" | Put your database ID in the Config node (Step 5). |
| Failed, "401", "Blog Ingest Token" in the note | The token in n8n doesn't match your site. Redo Step 1 and the `Blog Ingest Token` credential. |
| Failed, "503" | Your site isn't set up to accept drafts. On my site this means `POST_INGEST_TOKEN` or `SUPABASE_SERVICE_ROLE_KEY` is missing. Fix it and redeploy. |
| Failed, "429" or "quota" | Gemini's free daily quota is used up. Set the brief to Ready again later. The quota resets at midnight Pacific time. |
| Failed, "404" from Gemini | Google retired the model. Put the replacement name from the error in `GEMINI_MODEL`. |
| Failed, "Post too short" | Gemini wrote too little. Add more detail to the Description and set it to Ready again. |
| Done, but "email sent: NO" | Your site didn't send the approval email. On my site, check `RESEND_API_KEY` in Vercel and that the domain is verified in Resend. |
| Nothing happens at all | Check that the workflow is published and the integration is connected to Blog Briefs (Step 3). Then click **Execute workflow** and read the error. |

---

## License

MIT. See [LICENSE](LICENSE).
