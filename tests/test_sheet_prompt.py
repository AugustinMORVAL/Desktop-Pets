from extract_frames import COLS, ROWS
from sheet_prompt import sheet_prompt


def test_prompt_names_the_pet_in_the_users_words():
    assert "un corgi roux avec un bandana bleu" in sheet_prompt("  un corgi roux\n avec un bandana bleu ")


def test_blank_description_still_makes_a_usable_prompt():
    assert "a cute cat" in sheet_prompt("   ")


def test_prompt_asks_for_the_grid_the_app_cuts():
    text = sheet_prompt("a fox")
    assert f"exactly {COLS} columns and {len(ROWS)} rows" in text
    assert "facing right" in text


def test_prompt_lists_every_row_in_sheet_order():
    text = sheet_prompt("a fox")
    lines = [f"{n}. {anim}:" for n, anim in enumerate(ROWS, 1)]
    positions = [text.index(line) for line in lines]
    assert positions == sorted(positions)
