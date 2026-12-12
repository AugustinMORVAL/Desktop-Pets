"""The prompt a user pastes into an AI image tool (ChatGPT, Gemini…) to get a sprite sheet for their own pet.
No Qt here (docs/adr/0001).

The prompt is the repo's agent skill, .agents/skills/desktop-companion-sprite-sheet/SKILL.md (also linked from
.claude/skills/): edit it there. The app sends its body, without the front matter, under one line naming the pet,
and says so when the user sends a reference photo along."""
import re
import sys
from pathlib import Path
from urllib.parse import quote

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))  # repo root, or the .exe's bundled files
SKILL = BASE / ".agents" / "skills" / "desktop-companion-sprite-sheet" / "SKILL.md"
HEADER = "Create a sprite sheet for this desktop companion: {pet}\n\n"
FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n+", re.S)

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
    """The pet the header names: the user's words, the photo, or both. Neither: a cute cat."""
    pet = " ".join(description.split())
    if photo:
        return f"{pet} (use the attached photo as the reference character)" if pet else \
            "the character in the attached reference photo"
    return pet or "a cute cat"


def skill_body(skill: Path = SKILL) -> str:
    """The skill's instructions, without the front matter only agents read."""
    return FRONT_MATTER.sub("", skill.read_text(encoding="utf-8"), count=1)


def sheet_prompt(description: str, photo: bool = False, skill: Path = SKILL) -> str:
    """The whole prompt for a pet named or described in the user's own words (any language), drawn after a reference
    photo the user sends along with it when photo is set."""
    return HEADER.format(pet=subject(description, photo)) + skill_body(skill)
