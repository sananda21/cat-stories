"""
STEP 2: THE RETRIEVER
-----------------------
This is the "tool use" step. The planner (step 1) gave us a mood_keyword
per scene. Here, for each keyword, we call the Giphy search API — a real
external tool — and record what came back.

This is the same pattern real agents use for web search, database lookups,
or any external tool: take a piece of the plan, call an API, store the
result, and only decide what to actually DO with it in a later step.

Run it with:
    python 02_search_gifs.py

Requires 01_plan_story.py to have run first — it reads .current_story (a
one-line pointer file) to find which assets/stories/<slug>/ folder to read
story.json from and write candidates.json into.

Output:
    assets/stories/<slug>/candidates.json   <-- open this and look at what Giphy returned!
"""

import os
import re
import json
import requests
from dotenv import load_dotenv

load_dotenv()

ROOT = os.path.join(os.path.dirname(__file__), "..")
CURRENT_STORY_POINTER = os.path.join(ROOT, ".current_story")

GIPHY_API_KEY = os.environ.get("GIPHY_API_KEY")
GIPHY_SEARCH_URL = "https://api.giphy.com/v1/gifs/search"

CANDIDATES_PER_SCENE = 8

# HARD RULE: every gif must show a real, filmed cat — never a cartoon, illustration,
# CGI cat, or a character from an animated show/movie, even when the title says "cat".
# Giphy's search has no "real vs. animated" filter, so this regex screens titles for
# the usual tells (a studio/show credit, an unnatural fur color, franchise branding)
# before a candidate is even offered to the Critic step in 03_download_gifs.py.
FAKE_CAT_MARKERS = re.compile(
    r"cartoon|illustrat|anime|animated series|\bcgi\b|3d render|3d model|"
    r"pixar|disney|netflix|nickelodeon|dreamworks|paramount\+?|"
    r"hey duggee|veefriends|"
    r"season \d|episode \d|official trailer|the movie\b|"
    r"green cat|blue cat|purple cat|pink cat|rainbow cat",
    re.IGNORECASE,
)


def is_likely_real_cat(title: str) -> bool:
    """Screens a candidate's title for signs it's a cartoon/illustration rather than
    a real filmed cat. Titles alone can't fully confirm real footage — this is a
    first-pass filter, not a guarantee — but it catches the obvious fakes early."""
    return not FAKE_CAT_MARKERS.search(title or "")


def search_giphy(query: str, limit: int = CANDIDATES_PER_SCENE) -> list[dict]:
    """Queries Giphy's search endpoint and returns a trimmed list of real-cat candidates.
    Over-fetches from Giphy so that filtering out likely-fake results still leaves a
    full pool of `limit` candidates for the Critic step to choose from."""
    params = {
        "api_key": GIPHY_API_KEY,
        "q": f"cat {query}",   # always anchor the search to "cat"
        "limit": limit * 3,    # over-fetch to survive the real-cat filter below
        "rating": "g",          # family-friendly only
        "lang": "en",
    }
    resp = requests.get(GIPHY_SEARCH_URL, params=params, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    candidates = []
    for item in data.get("data", []):
        images = item.get("images", {})
        original = images.get("original", {})
        preview = images.get("fixed_width_small", {})
        title = item.get("title")
        if not original.get("url") or not is_likely_real_cat(title):
            continue
        candidates.append({
            "id": item.get("id"),
            "title": title,
            "rating": item.get("rating"),
            "url": original.get("url"),          # full-resolution gif — kept for reference/preview only
            "mp4_url": original.get("mp4"),       # what actually gets downloaded — a fraction of the gif's size, and real video means real pause/play in the browser
            "preview_url": preview.get("url"),    # small gif, used only for visually eyeballing candidates
            "giphy_page": item.get("url"),
        })
        if len(candidates) >= limit:
            break
    return candidates


if __name__ == "__main__":
    if not GIPHY_API_KEY:
        print("Missing GIPHY_API_KEY. Set it with:")
        print('  export GIPHY_API_KEY="your-key-here"')
        raise SystemExit(1)

    if not os.path.exists(CURRENT_STORY_POINTER):
        print("No current story found. Run 01_plan_story.py first.")
        raise SystemExit(1)
    with open(CURRENT_STORY_POINTER) as f:
        slug = f.read().strip()

    story_dir = os.path.join(ROOT, "assets", "stories", slug)
    story_path = os.path.join(story_dir, "story.json")
    with open(story_path) as f:
        story = json.load(f)

    results = {"title": story["title"], "scenes": []}

    for scene in story["scenes"]:
        query = scene["mood_keyword"]
        print(f"Searching Giphy for scene {scene['id']}: {query!r} ...")
        candidates = search_giphy(query)
        print(f"  -> found {len(candidates)} candidates")

        results["scenes"].append({
            "id": scene["id"],
            "caption": scene["caption"],
            "duration_ms": scene["duration_ms"],
            "mood_keyword": query,
            "candidates": candidates,
        })

    out_path = os.path.join(story_dir, "candidates.json")
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\nSaved to {os.path.abspath(out_path)}")
    print("Open that file — for each scene you'll see up to "
          f"{CANDIDATES_PER_SCENE} real gif options Giphy returned.")
