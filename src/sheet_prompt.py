"""The prompt a user pastes into an AI image tool (ChatGPT, Gemini…) to get a sprite sheet for their own pet.
No Qt here (docs/adr/0001).

The prompt itself is assets/prompts/sprite-sheet.md: edit that file to change it. Its {{pet}} is replaced by what
the user typed, and says so when they send a reference photo along."""
import sys
from pathlib import Path
from urllib.parse import quote

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))  # repo root, or the .exe's bundled files
TEMPLATE = BASE / "assets" / "prompts" / "sprite-sheet.md"
PET = "{{pet}}"

# AI image tools: name, page to open. "{}" is where a tool takes the prompt from its address (ChatGPT's ?q= fills
# the message box without sending it); the others open empty, the prompt on the clipboard to paste.
AI_TOOLS = (("ChatGPT", "https://chatgpt.com/?q={}"),
            ("Gemini", "https://gemini.google.com/app"),
            ("Copilot", "https://copilot.microsoft.com/"))


def tool_url(page: str, prompt: str) -> str:
    return page.replace("{}", quote(prompt, safe="")) if "{}" in page else page


def prefills(page: str) -> bool:
    return "{}" in page


def subject(description: str, photo: bool) -> str:
    """What goes in the template's {{pet}}: the user's words, the photo, or both. Neither: a cute cat."""
    pet = " ".join(description.split())
    if photo:
        return f"{pet} (use the attached photo as the reference character)" if pet else \
            "the character in the attached reference photo"
    return pet or "a cute cat"


def sheet_prompt(description: str, photo: bool = False, template: Path = TEMPLATE) -> str:
    """The whole prompt for a pet named or described in the user's own words (any language), drawn after a reference
    photo the user sends along with it when photo is set."""
    return template.read_text(encoding="utf-8").replace(PET, subject(description, photo))
