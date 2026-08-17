"""
STEP 1: THE PLANNER
--------------------
This calls Groq's chat API to generate the story script — a list of scenes,
each with a caption and a "mood keyword" for finding a matching cat gif later.

Unlike using a provider's SDK (a Python package that wraps the HTTP details
for you), this script makes the raw HTTP request itself with the `requests`
library, so every part of a REST call is visible: the URL, the method, the
headers, the JSON body, and the JSON response. Read the comments below —
this is the actual anatomy of an API call.

Run it with:
    python 01_plan_story.py "cats assemble for an epic mission"

Before generating anything, this also archives whatever story is currently
live at the root (if any) into assets/stories/<slugified-title>/ — so running
the pipeline again for a new day's theme no longer overwrites yesterday's
gifs. See archive_previous_story() below.

Output:
    story.json  <-- open this and read it after running!
"""

import sys
import os
import re
import json
import shutil
import requests

ROOT = os.path.join(os.path.dirname(__file__), "..")


def archive_previous_story():
    """If a story from a previous day's run is still sitting at the root
    (story.json/candidates.json/manifest.json + assets/gifs/*.gif), move it
    into assets/stories/<slugified-title>/ before this run overwrites those
    same filenames. Running the pipeline used to silently destroy the last
    story's gifs — this makes each day's story keep its own folder instead."""
    manifest_path = os.path.join(ROOT, "manifest.json")
    if not os.path.exists(manifest_path):
        return  # nothing from a previous run to archive

    with open(manifest_path) as f:
        old_title = json.load(f).get("title", "story")
    slug = re.sub(r"[^a-z0-9]+", "-", old_title.lower()).strip("-") or "story"

    archive_dir = os.path.join(ROOT, "assets", "stories", slug)
    os.makedirs(archive_dir, exist_ok=True)

    for name in ("story.json", "candidates.json", "manifest.json"):
        src = os.path.join(ROOT, name)
        if os.path.exists(src):
            shutil.move(src, os.path.join(archive_dir, name))

    gifs_dir = os.path.join(ROOT, "assets", "gifs")
    if os.path.isdir(gifs_dir):
        for fname in os.listdir(gifs_dir):
            if fname.endswith(".gif"):
                shutil.move(os.path.join(gifs_dir, fname), os.path.join(archive_dir, fname))

    # fix up the archived manifest's image paths so they still resolve
    # from their new home instead of pointing back at assets/gifs/
    archived_manifest_path = os.path.join(archive_dir, "manifest.json")
    if os.path.exists(archived_manifest_path):
        with open(archived_manifest_path) as f:
            archived_manifest = json.load(f)
        for scene in archived_manifest.get("scenes", []):
            fname = os.path.basename(scene["src"])
            scene["src"] = f"assets/stories/{slug}/{fname}"
        with open(archived_manifest_path, "w") as f:
            json.dump(archived_manifest, f, indent=2)

    print(f"Archived previous story {old_title!r} -> assets/stories/{slug}/\n")

# ---------------------------------------------------------------------------
# THE ENDPOINT: the address of the specific "resource" we're asking for.
# Groq mirrors OpenAI's API shape, so this path (/v1/chat/completions) is
# something you'll recognize across many providers.
# ---------------------------------------------------------------------------
GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"

# The model to use. Groq hosts several; this one is fast and free-tier friendly.
# If Groq has since retired this model name, check https://console.groq.com/docs/models
# and swap it in — the rest of this script doesn't change.
MODEL = "openai/gpt-oss-120b"

NUM_SCENES = 6

SYSTEM_PROMPT = f"""You are a comedy writer who plans short "cat story" video scripts.
Given a theme, you write a {NUM_SCENES}-scene beat sheet in the style of a movie parody
starring cats instead of the original characters — original jokes, original captions,
never copying real dialogue or characters from copyrighted movies.

Respond with ONLY valid JSON, no other text, matching this schema:

{{
  "title": "short punchy title for the story",
  "scenes": [
    {{
      "id": 1,
      "caption": "one short, funny caption for this scene (under 15 words)",
      "mood_keyword": "a 2-4 word search phrase for finding a matching cat gif, e.g. 'cat dramatic entrance'",
      "duration_ms": 2500
    }}
  ]
}}

Make each mood_keyword short (2-3 words), concrete, and visual — always use the singular
"cat" (never "cats"), followed by one simple action or expression, e.g. "cat sneaking",
"cat startled jump", "cat staring intensely", "cat sleeping curled up". Avoid abstract,
multi-cat, or wordy phrases (NOT "cats swirling together" or "cats sleeping piled") —
those rarely match real gif titles and return weak search results. Favor phrasing you'd
expect to see in an actual gif's title, since it will be used as a literal search query
against a real gif search engine. Vary the pacing: duration_ms between 1800 and 3500."""


def plan_story(theme: str) -> dict:
    """Makes one REST call to Groq and returns the parsed story dict."""

    # ------------------------------------------------------------------
    # HEADERS: metadata about the request, sent separately from the body.
    #   - Authorization proves who's calling (this is where your API key
    #     goes — never put it in the URL or the body).
    #   - Content-Type tells the server "the body below is JSON", so it
    #     knows how to parse it.
    # ------------------------------------------------------------------
    headers = {
        "Authorization": f"Bearer {os.environ['GROQ_API_KEY']}",
        "Content-Type": "application/json",
    }

    # ------------------------------------------------------------------
    # BODY: the actual payload of the request. For a chat API, this is
    # the conversation so far (system instructions + your message) plus
    # any settings. This whole dict gets serialized to a JSON string
    # and sent as the request body.
    # ------------------------------------------------------------------
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Theme: {theme}"},
        ],
        "temperature": 0.9,
        "response_format": {"type": "json_object"},  # ask Groq to guarantee valid JSON back
    }

    # ------------------------------------------------------------------
    # THE ACTUAL CALL: this is the one line that sends bytes over the
    # network. requests.post() blocks (waits) until the server responds,
    # then hands back a Response object — status code, headers, body,
    # all bundled together.
    # ------------------------------------------------------------------
    response = requests.post(GROQ_ENDPOINT, headers=headers, json=body, timeout=30)

    # ------------------------------------------------------------------
    # STATUS CODE CHECK: always check this before trusting the body.
    #   200-299 = success
    #   401 = your API key is missing/invalid
    #   429 = you're being rate-limited (too many requests too fast)
    #   500s = something broke on Groq's end, not yours
    # raise_for_status() throws an exception automatically if the code
    # isn't in the 200s, with the real error message from the server.
    # ------------------------------------------------------------------
    response.raise_for_status()

    # ------------------------------------------------------------------
    # PARSE THE RESPONSE BODY: .json() turns the raw response text into
    # a Python dict. A Groq/OpenAI-style chat response looks roughly like:
    #   { "choices": [ { "message": { "content": "...the actual text..." } } ] }
    # We have to reach into that structure to get the text we actually want.
    # ------------------------------------------------------------------
    data = response.json()
    raw_text = data["choices"][0]["message"]["content"].strip()

    return json.loads(raw_text)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Usage: python 01_plan_story.py "your theme here"')
        sys.exit(1)

    if "GROQ_API_KEY" not in os.environ:
        print("Missing GROQ_API_KEY. Set it with:")
        print('  export GROQ_API_KEY="your-key-here"')
        sys.exit(1)

    theme = sys.argv[1]

    archive_previous_story()

    print(f"Calling Groq to plan a story about: {theme!r}\n")

    story = plan_story(theme)

    out_path = os.path.join(ROOT, "story.json")
    with open(out_path, "w") as f:
        json.dump(story, f, indent=2)

    print(f"Title: {story['title']}")
    for scene in story["scenes"]:
        print(f"  Scene {scene['id']}: {scene['caption']}  [search: {scene['mood_keyword']}]")

    print(f"\nSaved to {os.path.abspath(out_path)}")
    print("Open that file and read it before moving to step 2.")
