from __future__ import annotations

from goh_faction_builder.goh_parser import extract_includes, iter_groups, parse, validate_balance


def test_parser_supports_nested_blocks_comments_strings_numbers() -> None:
    text = '''
; comment
{breed
    {behaviour soldier}
    {skin "ger_heer_43"}
    {inventory {item "k98" filled} {item "rifle_ger clip ammo" 60 5}}
}
'''
    root = parse(text)
    breed = next(iter_groups(root, "breed"))
    assert breed.head() == "breed"
    assert any(group.head() == "inventory" for group in iter_groups(breed))
    assert validate_balance(text) == []


def test_includes_and_from_are_detected() -> None:
    text = '{from "pattern rifle" (include "ability.inc")}'
    assert set(extract_includes(text)) == {"ability.inc", "pattern rifle"}


def test_balance_errors_have_location() -> None:
    errors = validate_balance("{breed {inventory}")
    assert errors
    assert errors[0].line >= 1
