from typetrace.text.script import script_name


def test_script_name_examples() -> None:
    assert script_name("Hello 123") == "Latin"
    assert script_name("Привет") == "Cyrillic"
    assert script_name("こんにちは") == "Japanese"
    assert script_name("تحليل") == "Arabic"
    assert script_name("漢字") == "CJK ideographs"
    assert script_name("한글") == "Korean"
