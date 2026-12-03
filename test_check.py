from check import parse

def test_reads_json_inside_text():
    assert parse('Sure: {"borough": "QUEENS", "month": "3"}') == {"borough": "QUEENS", "month": 3}

def test_rejects_bad_replies():
    assert parse("no idea") is None
    assert parse('{"month": 13}') is None
    assert parse('{"month": "March"}') is None

def test_drops_unknown_and_empty_keys():
    assert parse('{"borough": "", "zip": "07304"}') == {}
