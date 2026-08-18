"""
STEP 3: THE DOWNLOADER (+ CRITIC)
------------------------------------
This step takes the candidates.json from step 2, picks one gif per scene,
and actually downloads the file bytes into assets/gifs/ — so the final
site is fully self-hosted, not dependent on Giphy staying up or letting
us hotlink forever.

Picking is now a second Groq call, not just "take the first result": for
each scene, the candidate titles get handed to the model along with the
scene's caption and mood_keyword, and it picks whichever title actually
matches. This turns the pipeline into a "Retriever + Critic" loop instead
of "Retriever + first result" — the same Retriever call from step 2 still
does the finding, this step just adds judgment on top of what it found.

Run it with:
    python 03_download_gifs.py

Requires 02_search_gifs.py to have run first — it reads .current_story to
find which assets/stories/<slug>/ folder to read candidates.json from and
save gifs + manifest.json into. Every gif and every story's manifest lives
in that one self-contained folder, permanently — nothing here ever gets
overwritten by a later run, since each story gets a folder the moment
01_plan_story.py creates its title.

After saving, this also rebuilds assets/stories/index.json — the list
stories.html reads to know which stories exist and let the "Next Story"
button cycle between them.

Output:
    assets/stories/<slug>/scene_1.gif, scene_2.gif, ...
    assets/stories/<slug>/manifest.json
    assets/stories/index.json   <-- what stories.html reads to list all stories
"""

import os
import re
import json
import requests
from dotenv import load_dotenv

load_dotenv()

ROOT = os.path.join(os.path.dirname(__file__), "..")
CURRENT_STORY_POINTER = os.path.join(ROOT, ".current_story")
STORIES_DIR = os.path.join(ROOT, "assets", "stories")

GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")

# HARD RULE: every gif must show a real, filmed cat — never a cartoon, illustration,
# CGI cat, or a character from an animated show/movie, even when the title says "cat".
# 02_search_gifs.py already screens titles with this same pattern before a candidate
# reaches this step, but it's re-checked here as a backstop in case the Critic below
# still picks something that slipped through (or candidates.json was generated before
# this filter existed).
FAKE_CAT_MARKERS = re.compile(
    r"cartoon|illustrat|anime|animated series|\bcgi\b|3d render|3d model|"
    r"pixar|disney|netflix|nickelodeon|dreamworks|paramount\+?|"
    r"hey duggee|veefriends|"
    r"season \d|episode \d|official trailer|the movie\b|"
    r"green cat|blue cat|purple cat|pink cat|rainbow cat",
    re.IGNORECASE,
)


def is_likely_real_cat(title: str) -> bool:
    return not FAKE_CAT_MARKERS.search(title or "")


CRITIC_SYSTEM_PROMPT = """You are picking the best cat gif for one scene of a short story.
You'll be given the scene's caption, its search mood, and a numbered list of candidate
gif titles that a Giphy search already returned.

HARD RULE: only ever pick a real, filmed cat. Never a cartoon, illustration, CGI cat, or
a character from an animated show/movie — even if the title contains the word "cat" or
matches the mood perfectly. Treat a studio/show credit in the title (e.g. "GIF by
[Some Studio]"), the word "cartoon"/"illustration"/"anime", or an unnatural fur color
(green, blue, purple, pink, rainbow) as signs it's fake, and reject it even if nothing
else looks better.

Among the real-cat candidates, pick the ONE whose title is most clearly on-theme: doing
something that matches the mood and caption, over anything vague or only loosely related.

If NONE of the candidates look like a real filmed cat, respond with best_index: -1
instead of forcing a pick.

Respond with ONLY valid JSON matching this schema:
{"best_index": <int>, "reason": "<one short sentence>"}
best_index must be -1, or one of the indexes given (starting from 0)."""


def first_real_cat(candidates: list[dict]) -> dict | None:
    """Fallback used when the Critic is unavailable or comes back empty-handed:
    scans candidates in order and returns the first one that passes the same
    real-cat title filter as 02_search_gifs.py, instead of blindly taking #0."""
    for c in candidates:
        if is_likely_real_cat(c.get("title")):
            return c
    return None


def critic_pick_candidate(caption: str, mood_keyword: str, candidates: list[dict]) -> dict | None:
    """Asks Groq to judge which candidate's title best fits the scene, instead of
    blindly taking the first result. Falls back to first_real_cat() if the API key
    is missing, the call fails, or the critic rejects every candidate as fake."""
    if not candidates:
        return None
    if not GROQ_API_KEY:
        return first_real_cat(candidates)

    listing = "\n".join(
        f"{i}: {c.get('title') or '(untitled)'}" for i, c in enumerate(candidates)
    )
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": CRITIC_SYSTEM_PROMPT},
            {"role": "user", "content": (
                f"Scene caption: {caption}\n"
                f"Search mood: {mood_keyword}\n"
                f"Candidates:\n{listing}"
            )},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }

    try:
        resp = requests.post(GROQ_ENDPOINT, headers=headers, json=body, timeout=30)
        resp.raise_for_status()
        raw_text = resp.json()["choices"][0]["message"]["content"].strip()
        parsed = json.loads(raw_text)
        best_index = parsed.get("best_index")
        reason = parsed.get("reason", "")

        if isinstance(best_index, int) and 0 <= best_index < len(candidates):
            chosen = candidates[best_index]
            if is_likely_real_cat(chosen.get("title")):
                print(f"  critic picked #{best_index}: {reason}")
                return chosen
            print(f"  critic picked #{best_index} but its title looks fake, overriding")
        elif best_index == -1:
            print(f"  critic found no real cat among the candidates: {reason}")
    except Exception as e:
        print(f"  critic call failed ({e}), falling back to first real-cat candidate")

    return first_real_cat(candidates)


def download_file(url: str, dest_path: str) -> None:
    resp = requests.get(url, stream=True, timeout=20)
    resp.raise_for_status()
    with open(dest_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)


def rebuild_stories_index(slug: str, title: str) -> None:
    """Scans assets/stories/ for every folder with a manifest.json and writes
    assets/stories/index.json — the list stories.html loads to know which
    stories exist. New stories are appended in creation order (not
    re-sorted), so "Next Story" cycles chronologically and wraps around."""
    index_path = os.path.join(STORIES_DIR, "index.json")
    entries = []
    if os.path.exists(index_path):
        with open(index_path) as f:
            entries = json.load(f)

    if not any(e["slug"] == slug for e in entries):
        entries.append({"slug": slug, "title": title})
    else:
        for e in entries:
            if e["slug"] == slug:
                e["title"] = title

    with open(index_path, "w") as f:
        json.dump(entries, f, indent=2)
    print(f"\nassets/stories/index.json now lists {len(entries)} stor{'y' if len(entries) == 1 else 'ies'}.")


if __name__ == "__main__":
    if not os.path.exists(CURRENT_STORY_POINTER):
        print("No current story found. Run 01_plan_story.py first.")
        raise SystemExit(1)
    with open(CURRENT_STORY_POINTER) as f:
        slug = f.read().strip()

    story_dir = os.path.join(STORIES_DIR, slug)

    candidates_path = os.path.join(story_dir, "candidates.json")
    with open(candidates_path) as f:
        data = json.load(f)

    manifest = {"title": data["title"], "scenes": []}

    if not GROQ_API_KEY:
        print("Note: GROQ_API_KEY not set — falling back to first candidate per scene.\n")

    for scene in data["scenes"]:
        chosen = critic_pick_candidate(scene["caption"], scene["mood_keyword"], scene["candidates"])
        if not chosen:
            print(f"Scene {scene['id']}: no usable candidate found, skipping.")
            continue

        # Prefer the mp4 rendition Giphy already generates for every gif — a
        # fraction of the gif's file size, and a real <video> in the browser
        # gets actual pause/play, unlike an animated <img> gif. Fall back to
        # the gif itself on the rare candidate missing an mp4 rendition.
        source_url = chosen.get("mp4_url") or chosen["url"]
        ext = "mp4" if chosen.get("mp4_url") else "gif"
        filename = f"scene_{scene['id']}.{ext}"
        dest_path = os.path.join(story_dir, filename)

        print(f"Scene {scene['id']}: downloading {chosen['title'] or chosen['id']!r} ({ext}) ...")
        download_file(source_url, dest_path)
        print(f"  -> saved to assets/stories/{slug}/{filename}")

        manifest["scenes"].append({
            "id": scene["id"],
            "caption": scene["caption"],
            "mood_keyword": scene["mood_keyword"],   # shown as a small pill in the viewer
            "duration_ms": scene["duration_ms"],
            "src": f"assets/stories/{slug}/{filename}",   # relative path stories.html will use
            "source_credit": chosen.get("giphy_page"),
        })

    out_path = os.path.join(story_dir, "manifest.json")
    with open(out_path, "w") as f:
        json.dump(manifest, f, indent=2)

    print(f"\nDone. {len(manifest['scenes'])} gifs downloaded to assets/stories/{slug}/")
    print(f"manifest.json written to {os.path.abspath(out_path)}")

    rebuild_stories_index(slug, manifest["title"])
    print("stories.html reads assets/stories/index.json — no more API calls needed after this.")
