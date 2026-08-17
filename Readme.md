# Cat Stories 🐾

A small, self-contained pipeline that turns a theme ("cats assemble for a mission")
into a fully self-hosted cat gif slideshow with captions. Built as a learning project
for understanding a simple LLM + tool-use agent pipeline, end to end.

**Live site:** _(add your GitHub Pages URL here once deployed)_

## The idea

This is **not** a live/dynamic site. The pipeline runs once, on your machine,
and produces a finished story (gif files + a manifest describing them). The
webpage itself (`stories.html`) makes zero API calls — it just reads the
files the pipeline already produced. That split — "do the expensive/variable
work offline, serve something simple and fast" — is a common real-world pattern.

Notice the formula in both — one clear action + one clear emotional beat + a visual style note, all in a single sentence. 
That's a good template for your own caption + mood_keyword pairs.

## The pipeline, in order

| Step | Script | What it does | What it produces |
| 1 | `scripts/01_plan_story.py` | Calls **Groq's chat API** (raw REST call via `requests`, no SDK) to write a scene-by-scene script | `story.json` |
| 2 | `scripts/02_search_gifs.py` | Calls the **Giphy API** to search for candidate gifs per scene | `candidates.json` |
| 3 | `scripts/03_download_gifs.py` | Picks a candidate per scene, downloads the actual file | `assets/gifs/*.gif`, `manifest.json` |
| — | `stories.html` | Reads `manifest.json` and plays the story as a slideshow | (nothing — just displays) |

Run them **in order** — each one reads the previous step's output file.
Open each JSON file after it's generated and actually read it; that's the
best way to understand what each stage is doing.

Note: step 1 deliberately uses the `requests` library directly instead of
an SDK, so every part of the HTTP call — the endpoint, the headers, the
JSON body, the status code, the response parsing — stays visible in the
code instead of being hidden behind a library.

## Setup

1. **Get a free Groq API key** at
   [console.groq.com](https://console.groq.com) — free tier, no credit
   card required for basic use.
2. **Get a free Giphy API key** at
   [developers.giphy.com](https://developers.giphy.com) — instant signup,
   no cost for the search endpoint at this scale.
3. Install dependencies:
   ```bash
   python3 -m venv venv
   source venv/bin/activate      # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. Set your API keys as environment variables:
   ```bash
   export GROQ_API_KEY=""
   export GIPHY_API_KEY="your-giphy-key"
   ```

## Running it

```bash
cd scripts
python 01_plan_story.py "cats assemble for an epic mission"
python 02_search_gifs.py
python 03_download_gifs.py
```

Then open `stories.html` directly in your browser (or serve the folder
locally) to watch the finished story.

## Ideas for extending it (once the basic pipeline works)

- **Add a Critic step**: after step 2, make another Groq API call that
  looks at each candidate's title and picks the one that best matches the
  caption, instead of always taking the first result. This turns the
  pipeline into a proper Retriever → Critic loop.
- **Regenerate a single scene**: write a small script that re-runs steps
  2–3 for just one scene ID, so you can swap out a gif you don't like
  without rebuilding the whole story.
- **Multiple stories**: instead of one `manifest.json`, generate several
  and add a picker on `stories.html` to choose between them.

## Deploying

Same flow as the `cat-break` repo — `git init`, commit, push to a new
GitHub repo named `cat-stories`, then enable GitHub Pages from
Settings → Pages → Deploy from branch → `main` / root.

## Note on content

Gifs are sourced from Giphy's public library via their search API, and
downloaded once into `assets/gifs/`. Captions and scene structure are
original, generated per-run — this project does not reproduce or reference
any specific copyrighted movie scene, characters, or dialogue.

