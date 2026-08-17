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

Every story gets its own folder — assets/stories/<slugified-title>/ — created
right here in step 1, so nothing from a previous day's story ever gets
overwritten by a new run. Steps 2 and 3 find out which folder to use by
reading .current_story, a one-line pointer file this script writes.

Output:
    assets/stories/<slug>/story.json  <-- open this and read it after running!
"""

import sys
import os
import re
import json
import requests

ROOT = os.path.join(os.path.dirname(__file__), "..")
CURRENT_STORY_POINTER = os.path.join(ROOT, ".current_story")


def slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "story"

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

    print(f"Calling Groq to plan a story about: {theme!r}\n")

    story = plan_story(theme)
    slug = slugify(story["title"])

    story_dir = os.path.join(ROOT, "assets", "stories", slug)
    os.makedirs(story_dir, exist_ok=True)

    with open(CURRENT_STORY_POINTER, "w") as f:
        f.write(slug)

    out_path = os.path.join(story_dir, "story.json")
    with open(out_path, "w") as f:
        json.dump(story, f, indent=2)

    print(f"Title: {story['title']}")
    for scene in story["scenes"]:
        print(f"  Scene {scene['id']}: {scene['caption']}  [search: {scene['mood_keyword']}]")

    print(f"\nSaved to {os.path.abspath(out_path)}")
    print("Open that file and read it before moving to step 2.")
