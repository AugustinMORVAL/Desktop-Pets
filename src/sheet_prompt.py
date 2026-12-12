"""The prompt a user pastes into an AI image tool (ChatGPT, Gemini…) to get a sprite sheet for their own pet.
No Qt here (docs/adr/0001).

Each row's frames are described as the app plays them (pet_life.py): the sit row goes from standing to seated,
the sleep row from seated to curled up asleep, the jump row from crouch to landing."""
from extract_frames import COLS, ROWS

ROW_FRAMES = {
    "idle": "standing still, breathing, tail swaying; frame 4 has its eyes closed (a slow blink)",
    "walk": "a looping walk cycle",
    "run": "a looping run cycle, faster and stretched out",
    "sit": "frame 1 standing, then lowering its back end, frame 6 fully seated",
    "sleep": "frame 1 seated, lying down, frames 4 to 6 curled up asleep with eyes closed, breathing",
    "jump": "frames 1-2 crouching, frame 3 leaping up, frame 4 at the top, frames 5-6 landing",
    "play": "seated, playfully swatting at something with a front paw",
    "stretch": "frame 1 standing, front legs reaching forward with the back end up, then standing again in frame 6",
}
assert list(ROW_FRAMES) == ROWS  # one line per row, in the sheet's order

AI_TOOLS = (("ChatGPT", "https://chatgpt.com/"), ("Gemini", "https://gemini.google.com/"))


def sheet_prompt(description: str) -> str:
    """The whole prompt for a pet described in the user's own words (any language); a blank one gets a cute cat."""
    pet = " ".join(description.split()) or "a cute cat"
    rows = "\n".join(f"{n}. {anim}: {ROW_FRAMES[anim]}" for n, anim in enumerate(ROWS, 1))
    return f"""Draw a sprite sheet for a little 2D desktop pet: {pet}.
If I attached a photo, make the pet look like the animal in it.

Layout, strictly:
- One image: a grid of exactly {COLS} columns and {len(ROWS)} rows, every cell the same size.
- One flat background colour (pure white) everywhere. No grid lines, borders, text, numbers or labels.
- No ground, shadows or scenery: only the pet.
- Leave empty space around every pose so each one stays inside its own cell, never touching or crossing into the next.

The pet:
- The same character in every cell: same size, colours and style; whole body visible, never cut off.
- Seen from the side, always facing right.
- Cute cartoon style with clean outlines and flat colours.

Each row is one {COLS}-frame animation, read left to right. Rows from top to bottom:
{rows}
"""
