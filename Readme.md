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

## The pipeline, in order

| Step | Script | What it does | What it produces |
| --- | --- | --- | --- |
| 1 | `scripts/01_plan_story.py` | Calls **Groq's chat API** (raw REST call via `requests`, no SDK) to write a scene-by-scene script, and creates that story's own folder | `assets/stories/<slug>/story.json` |
| 2 | `scripts/02_search_gifs.py` | Calls the **Giphy API** to search for candidate gifs per scene, pre-filtering titles for obvious cartoons/mascots | `assets/stories/<slug>/candidates.json` |
| 3 | `scripts/03_download_gifs.py` | A second Groq call (the **Critic**) judges the candidates and picks the best real-cat match per scene, downloads it, and rebuilds the story index | `assets/stories/<slug>/scene_*.gif`, `manifest.json`, `assets/stories/index.json` |
| — | `stories.html` | Reads `index.json` + each story's `manifest.json` and plays them as a slideshow | (nothing — just displays) |

Run steps **1 → 2 → 3 in order** — each one reads the previous step's output.
Open each JSON file after it's generated and actually read it; that's the
best way to understand what each stage is doing.

Note: step 1 deliberately uses the `requests` library directly instead of
an SDK, so every part of the HTTP call — the endpoint, the headers, the
JSON body, the status code, the response parsing — stays visible in the
code instead of being hidden behind a library.

## Retriever + Critic: keeping the cats real

Every gif has to be a real, filmed cat — never a cartoon, illustration, or
CGI character, even when Giphy's own title says "cat." This is enforced in
two layers:

1. **The Retriever** (step 2) screens titles against a regex for the usual
   tells — a studio/show credit, the words "cartoon"/"illustration"/"anime",
   an unnatural fur color — before a candidate is even considered.
2. **The Critic** (step 3) is a second, separate Groq call that judges the
   surviving candidates by title and picks the best match, or explicitly
   returns "none of these are real" rather than forcing a bad pick.

Even with both layers, title-only judgment has a real blind spot: neither
step can actually *see* the image, so a well-disguised fake (an unfamiliar
mascot brand, a dog or a bald eagle mislabeled "cat") can still slip
through. The reliable fix has been a human/AI visual pass — actually
opening the candidate images before finalizing a story — which is why the
pipeline scripts alone shouldn't be treated as a guarantee; treat their
picks as a strong first draft, not a final answer.

## Multiple stories

Each run of the pipeline creates its own folder —
`assets/stories/<slugified-title>/`, containing that story's `story.json`,
`candidates.json`, `manifest.json`, and gifs — so running the pipeline again
for a new day's theme never overwrites a previous story. `03_download_gifs.py`
also maintains `assets/stories/index.json`, the list `stories.html` reads to
know which stories exist.

On the live page, stories load starting with the most recently generated
one, and the **"Next Story →"** button cycles forward through every story
in the archive (wrapping back to the first after the last).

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
4. Set your API keys as environment variables (or put them in a `.env`
   file — see `.gitignore`, it's already excluded from version control):
   ```bash
   export GROQ_API_KEY="your-groq-key"
   export GIPHY_API_KEY="your-giphy-key"
   ```

## Running it

```bash
cd scripts
python 01_plan_story.py "cats assemble for an epic mission"
python 02_search_gifs.py
python 03_download_gifs.py
```

Run this again any time with a new theme to add another story to the
archive — nothing from a previous run gets overwritten. Then open
`stories.html` directly in your browser (or serve the folder locally) to
watch the stories, cycling between them with "Next Story."

## Deploying

Pushed to GitHub and served via **GitHub Pages** (Settings → Pages →
Deploy from branch → `main` / root). `index.html` is the landing page;
`stories.html` is the viewer itself.

## Note on content

Gifs are sourced from Giphy's public library via their search API, and
downloaded once into each story's `assets/stories/<slug>/` folder. Captions
and scene structure are original, generated per-run — this project does not
reproduce or reference any specific copyrighted movie scene, characters, or
dialogue.
