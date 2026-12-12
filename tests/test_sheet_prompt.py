from urllib.parse import parse_qs, urlparse

from sheet_prompt import AI_TOOLS, PET, TEMPLATE, prefills, sheet_prompt, tool_url


def test_the_prompt_is_the_markdown_file_with_the_pet_filled_in():
    template = TEMPLATE.read_text(encoding="utf-8")
    assert PET in template
    assert sheet_prompt("a fox") == template.replace(PET, "a fox")


def test_editing_the_file_changes_the_prompt(tmp_path):
    template = tmp_path / "sprite-sheet.md"
    template.write_text("Draw {{pet}} as pixel art.", encoding="utf-8")
    assert sheet_prompt("a fox", template=template) == "Draw a fox as pixel art."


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
