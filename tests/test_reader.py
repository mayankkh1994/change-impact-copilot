"""Reading CSV files (AC1.4, AC1.6, R2, AC8.2, AC8.3)."""

import pytest
from conftest import BOM_HEADER, DOCUMENTS_HEADER, PARTS_HEADER, link, part

from change_impact import reader
from change_impact.formats import BOM, DOCUMENTS, MAX_FILE_BYTES, PARTS
from change_impact.reader import read_file


@pytest.fixture
def read(tmp_path):
    def read_bytes(data, file_format=PARTS):
        path = tmp_path / "input.csv"
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return read_file(path, file_format)

    return read_bytes


def messages(content):
    return [str(error) for error in content.errors]


def test_ac1_4_other_layouts_give_the_same_values(read):
    plain = read(f"{BOM_HEADER}\nA,B,2,g\nB,C,3,mm\n", BOM)
    values = [row for _, row in plain.rows]
    assert values[0] == {"parent_part": "A", "child_part": "B", "quantity": "2", "unit": "g"}

    reordered = read("unit,quantity,child_part,parent_part\ng,2,B,A\nmm,3,C,B\n", BOM)
    byte_order_mark = read(b"\xef\xbb\xbf" + f"{BOM_HEADER}\nA,B,2,g\nB,C,3,mm\n".encode(), BOM)
    windows = read(f"{BOM_HEADER}\r\nA,B,2,g\r\nB,C,3,mm\r\n", BOM)
    blank = read(f"\n{BOM_HEADER}\n\nA,B,2,g\n,,,\n  \nB,C,3,mm\n\n", BOM)
    for other in (reordered, byte_order_mark, windows, blank):
        assert messages(other) == []
        assert [row for _, row in other.rows] == values


def test_ac1_4_row_numbers_match_a_spreadsheet(read):
    content = read(f"{PARTS_HEADER}\n\n{part('A')}\n{part('B', description='"x\ny"')}\n{part('C')}")
    assert [row for row, _ in content.rows] == [3, 4, 5]


def test_ac1_6_unknown_column_gives_a_warning(read):
    content = read(f"{BOM_HEADER},colour\nA,B,1,each,red\n", BOM)
    assert messages(content) == []
    assert len(content.rows) == 1
    assert "colour" not in content.rows[0][1]
    [warning] = content.warnings
    assert "input.csv" in str(warning)
    assert "colour" in str(warning)


def test_ac2_1_missing_file_or_folder(tmp_path):
    for path in (tmp_path / "missing.csv", tmp_path):
        content = read_file(path, PARTS)
        assert len(content.errors) == 1
        assert path.name in messages(content)[0]
        assert "not found" in messages(content)[0]


@pytest.mark.parametrize(
    "data",
    [
        b"PK\x03\x04\x14\x00\x06\x00",
        f"{PARTS_HEADER}\nA,A,caf\xe9,die,,released\n".encode("latin-1"),
        f"{PARTS_HEADER}\n{part('A')}\n".encode("utf-16"),
        f"{PARTS_HEADER}\nA\0,A,x,die,,released\n".encode(),
    ],
)
def test_ac2_2_not_utf8_text(read, data):
    [message] = messages(read(data))
    assert "input.csv" in message
    assert "not a UTF-8 CSV file" in message


def test_ac2_3_missing_and_repeated_columns(read):
    found = messages(read("parent_part,quantity,quantity\nA,1,1\n", BOM))
    assert len(found) == 3
    assert all("input.csv" in message for message in found)
    assert "child_part is missing" in found[0]
    assert "quantity appears 2 times" in found[1]
    assert "unit is missing" in found[2]


def test_ac2_3_header_names_must_match_exactly(read):
    [message] = messages(read("Parent_Part,child_part,quantity,unit\nA,B,1,g\n", BOM))
    assert "parent_part is missing" in message


@pytest.mark.parametrize("data", ["", "\n\n"])
def test_ac2_3_empty_file_reports_all_columns(read, data):
    found = messages(read(data))
    assert len(found) == len(PARTS.columns)
    for column, message in zip(PARTS.columns, found, strict=True):
        assert f"{column} is missing" in message


@pytest.mark.parametrize(("header", "file_format"), [(PARTS_HEADER, PARTS), (BOM_HEADER, BOM)])
def test_ac2_4_header_without_data(read, header, file_format):
    [message] = messages(read(f"{header}\n\n", file_format))
    assert "input.csv" in message
    assert "no data" in message


def test_ac1_7_documents_may_have_no_data(read):
    content = read(f"{DOCUMENTS_HEADER}\n", DOCUMENTS)
    assert content.is_complete
    assert content.rows == []


def test_ac2_5_unclosed_quote_names_the_first_row_of_the_record(read):
    content = read(f'{BOM_HEADER}\nA,B,1,g\n\nA,"C,1,g\nA,D,1,g\nA,E,1,g\n', BOM)
    [error] = content.errors
    assert error.row == 4
    assert "quote" in error.message
    assert "input.csv" in str(error)
    assert len(content.rows) == 1
    assert not content.is_complete


def test_ac2_5_text_after_a_closing_quote(read):
    [error] = read(f'{BOM_HEADER}\nA,"B"x,1,g\n', BOM).errors
    assert error.row == 2


def test_ac2_5_faulty_header(read):
    [error] = read(f'"{BOM_HEADER}\nA,B,1,g\n', BOM).errors
    assert error.row == 1


def test_ac2_5_oversized_value(read):
    [error] = read(f"{BOM_HEADER}\nA,B,1,g\nA,{'x' * 200_000},1,g\n", BOM).errors
    assert error.row == 3
    assert "too long" in error.message


def test_ac2_5_wrong_number_of_values_is_reported_for_each_row(read):
    content = read(f"{BOM_HEADER}\nA,B,1\n{link('A', 'C')}\nA,D,1,g,extra\n", BOM)
    assert [error.row for error in content.errors] == [2, 4]
    assert "3 values" in content.errors[0].message
    assert "5 values" in content.errors[1].message
    assert len(content.rows) == 1


@pytest.mark.parametrize("file_format", [PARTS, BOM, DOCUMENTS])
def test_ac8_2_row_limit(read, file_format):
    header = ",".join(file_format.columns)
    row = "x" + "," * (len(file_format.columns) - 1) + "\n"
    assert read(f"{header}\n\n" + row * file_format.max_rows, file_format).is_complete

    content = read(f"{header}\n" + row * (file_format.max_rows + 1), file_format)
    [message] = messages(content)
    assert "input.csv" in message
    assert f"{file_format.max_rows:,}" in message
    assert content.rows == []


def test_ac8_3_file_size_limit_is_checked_before_parsing(tmp_path, monkeypatch):
    def must_not_run(*_):
        raise AssertionError("the file was parsed")

    monkeypatch.setattr(reader, "_read_rows", must_not_run)
    path = tmp_path / "large.csv"
    with path.open("wb") as file:
        file.truncate(MAX_FILE_BYTES + 1)
    [message] = messages(read_file(path, BOM))
    assert "large.csv" in message
    assert "50 MB" in message
