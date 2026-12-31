import sys
from urllib.parse import parse_qs, urlparse

import pytest

from extract_frames import COLS, ROWS
from sheet_prompt import AI_TOOLS, SKILL, prefills, sheet_prompt, skill_body, tool_url


def test_the_prompt_is_the_skill_under_a_line_naming_the_pet():
    text = sheet_prompt("a fox")
    assert text.startswith("Create a sprite sheet for this desktop companion: a fox\n\n# Desktop Companion Sprite Sheet")
    assert text.endswith(skill_body())


def test_the_skill_has_front_matter_the_app_never_sends():
    assert SKILL.read_text(encoding="utf-8").startswith("---\nname: desktop-companion-sprite-sheet\n")
    assert "name:" not in sheet_prompt("a fox")


def test_editing_the_skill_changes_the_prompt(tmp_path):
    skill = tmp_path / "SKILL.md"
    skill.write_text("---\nname: x\ndescription: y\n---\n\nDraw it as pixel art.\n", encoding="utf-8")
    assert sheet_prompt("a fox", skill=skill) == ("Create a sprite sheet for this desktop companion: a fox\n\n"
                                                 "Draw it as pixel art.\n")


def test_claude_finds_the_same_skill():
    link = SKILL.parents[3] / ".claude" / "skills" / SKILL.parent.name
    if sys.platform.startswith("win") and not link.is_symlink():
        pytest.skip("git checked the link out as a text file (core.symlinks off)")
    assert link.resolve() == SKILL.parent.resolve()


def test_prompt_names_the_pet_in_the_users_words():
    assert "un corgi roux avec un bandana bleu" in sheet_prompt("  un corgi roux\n avec un bandana bleu ")


def test_blank_description_still_makes_a_usable_prompt():
    assert "a cute cat" in sheet_prompt("   ")


def test_with_a_photo_the_prompt_points_at_it():
    text = sheet_prompt("Rex", photo=True)
    assert "Rex" in text and "attached photo" in text


def test_a_photo_alone_is_enough():
    text = sheet_prompt("  ", photo=True)
    assert "attached reference photo" in text and "a cute cat" not in text


def test_without_a_photo_the_prompt_never_mentions_one():
    assert "photo" not in sheet_prompt("a ginger corgi")


def test_chatgpt_opens_with_the_whole_prompt_in_its_message_box():
    page = dict(AI_TOOLS)["ChatGPT"]
    prompt = sheet_prompt("un corgi roux & un bandana #bleu")
    assert prefills(page)
    assert parse_qs(urlparse(tool_url(page, prompt)).query)["q"] == [prompt]


def test_tools_without_a_prompt_address_open_as_they_are():
    page = dict(AI_TOOLS)["Gemini"]
    assert not prefills(page) and tool_url(page, "anything") == page


def test_the_prompt_asks_for_the_grid_the_app_cuts():
    assert f"exactly {COLS} columns × {len(ROWS)} rows" in sheet_prompt("a fox")
