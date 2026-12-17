"""Tests for the file-import helpers in app.py (extracted via ast, UI not executed)."""
import io
import json
import os
import xml.etree.ElementTree as ET

import pandas as pd
import pytest

from conftest import APP, EXAMPLES, ROOT_CSV, import_bins, import_items, requires_root_csv, upload

parse_uploaded_file = APP["parse_uploaded_file"]
normalize_columns = APP["normalize_columns"]
validate_items_df = APP["validate_items_df"]
validate_bins_df = APP["validate_bins_df"]


def read(path):
    with open(path, "rb") as f:
        return f.read()


# ───────────── bundled sample files ─────────────

def test_examples_sample_items_csv():
    ok, msg, df = import_items("sample_items.csv", read(os.path.join(EXAMPLES, "sample_items.csv")))
    assert ok, msg
    assert len(df) == 6
    assert df["qty"].sum() == 4 + 2 + 6 + 10 + 1 + 8
    assert list(df["name"])[0] == "Laptop Box"


def test_examples_sample_bins_csv():
    ok, msg, df = import_bins("sample_bins.csv", read(os.path.join(EXAMPLES, "sample_bins.csv")))
    assert ok, msg
    assert df[["w", "h", "d"]].values.tolist() == [[120, 80, 80], [100, 60, 50]]


def test_examples_sample_items_xml():
    ok, msg, df = import_items("sample_items.xml", read(os.path.join(EXAMPLES, "sample_items.xml")))
    assert ok, msg
    assert list(df["name"]) == ["Laptop Box", "Monitor Box", "Server Unit"]
    assert list(df["qty"]) == [4, 2, 1]
    assert df["w"].dtype.kind in "if"


@requires_root_csv
def test_root_turkish_furniture_csv():
    ok, msg, df = import_items(os.path.basename(ROOT_CSV), read(ROOT_CSV))
    assert ok, msg
    assert len(df) == 16
    assert {"name", "w", "h", "d", "qty", "weight"} <= set(df.columns)
    assert df["qty"].sum() == 34
    row = df[df["name"] == "Buzdolabi"].iloc[0]
    assert (row.w, row.h, row.d, row.weight) == (70, 185, 75, 90)


# ───────────── separators / formats ─────────────

@pytest.mark.parametrize("sep", [",", ";", "\t"])
def test_csv_separators(sep):
    data = sep.join(["name", "w", "h", "d", "qty"]) + "\n" + sep.join(["A", "1", "2", "3", "4"]) + "\n"
    ok, msg, df = import_items("x.csv", data)
    assert ok, msg
    assert df.iloc[0][["w", "h", "d", "qty"]].tolist() == [1, 2, 3, 4]


def test_csv_with_utf8_bom():
    ok, msg, df = import_items("bom.csv", b"\xef\xbb\xbfw,h,d\n1,2,3\n")
    assert ok, msg


def test_json_list_wrapper_and_single_object():
    lst = json.dumps([{"name": "a", "w": 1, "h": 2, "d": 3, "qty": 2}])
    wrap = json.dumps({"items": [{"name": "a", "width": 1, "height": 2, "depth": 3}]})
    single = json.dumps({"w": 1, "h": 2, "d": 3})
    for data in (lst, wrap, single):
        ok, msg, df = import_items("x.json", data)
        assert ok, msg
        assert len(df) == 1


def test_json_bins_wrapper():
    ok, msg, df = import_bins("b.json", json.dumps({"bins": [{"w": 10, "h": 10, "d": 10}]}))
    assert ok and len(df) == 1


def test_json_scalar_is_rejected_gracefully():
    ok, msg, df = import_items("x.json", "42")
    assert not ok and "Missing required columns" in msg


def test_xlsx_roundtrip():
    buf = io.BytesIO()
    pd.DataFrame({"Ürün": ["Koli"], "Genişlik": [10], "Yükseklik": [20], "Derinlik": [30], "Adet": [3]}).to_excel(buf, index=False)
    ok, msg, df = import_items("x.xlsx", buf.getvalue())
    assert ok, msg
    assert df.iloc[0][["name", "w", "h", "d", "qty"]].tolist() == ["Koli", 10, 20, 30, 3]


def test_real_legacy_xls_file():
    """.xls is advertised by the uploader (type=[..., 'xls', ...]) but parse_excel
    always forces engine='openpyxl', which cannot read the legacy BIFF format."""
    xlwt = pytest.importorskip("xlwt")
    wb = xlwt.Workbook()
    ws = wb.add_sheet("s")
    for c, v in enumerate(["name", "w", "h", "d", "qty"]):
        ws.write(0, c, v)
    for c, v in enumerate(["A", 1, 2, 3, 1]):
        ws.write(1, c, v)
    buf = io.BytesIO()
    wb.save(buf)
    ok, msg, df = import_items("legacy.xls", buf.getvalue())
    assert ok and len(df) == 1


def test_excel_with_numeric_header_does_not_crash():
    """normalize_columns calls col.strip() -> AttributeError for non-string headers
    (e.g. a year '2024' header cell in Excel)."""
    buf = io.BytesIO()
    pd.DataFrame({2024: [1], "w": [1], "h": [2], "d": [3]}).to_excel(buf, index=False)
    ok, msg, df = import_items("x.xlsx", buf.getvalue())
    assert ok, msg


def test_unsupported_extension():
    with pytest.raises(ValueError, match="Unsupported"):
        parse_uploaded_file(upload("x.txt", "w,h,d\n1,2,3\n"))


def test_extension_is_case_insensitive():
    ok, msg, df = import_items("X.CSV", "w,h,d\n1,2,3\n")
    assert ok


# ───────────── Turkish / flexible column names ─────────────

@pytest.mark.parametrize("header,expected", [
    ("isim;genişlik;yükseklik;derinlik;adet", ["name", "w", "h", "d", "qty"]),
    ("urun;genislik;yukseklik;derinlik;miktar", ["name", "w", "h", "d", "qty"]),
    ("ad;en;boy;uzunluk;sayı", ["name", "w", "h", "d", "qty"]),
    ("Ürün Adı;Genişlik (cm);Yükseklik (cm);Derinlik (cm);Adet", ["name", "w", "h", "d", "qty"]),
    ("Item_Name,Width_cm,Height_cm,Depth_cm,Quantity", ["name", "w", "h", "d", "qty"]),
    ("Product,Length,Width,Height,Count", ["name", "d", "w", "h", "qty"]),
])
def test_column_name_detection(header, expected):
    sep = ";" if ";" in header else ","
    data = header + "\n" + sep.join(["X", "1", "2", "3", "4"]) + "\n"
    df = normalize_columns(parse_uploaded_file(upload("x.csv", data)))
    assert list(df.columns) == expected


def test_turkish_uppercase_headers():
    """Python's str.lower() turns 'İ' into 'i̇' (i + U+0307), so upper-case Turkish
    headers such as 'GENİŞLİK' / 'DERİNLİK' are not recognised."""
    data = "İSİM,GENİŞLİK,YÜKSEKLİK,DERİNLİK,ADET\nKutu,10,20,30,2\n"
    ok, msg, df = import_items("x.csv", data)
    assert ok, msg


def test_windows_1254_encoded_turkish_csv():
    """Excel on Turkish Windows saves 'CSV' as cp1254 by default; parse_csv only
    tries UTF-8 and raises UnicodeDecodeError."""
    data = "isim;genişlik;yükseklik;derinlik;adet\nÇanta;10;20;30;2\n".encode("cp1254")
    ok, msg, df = import_items("x.csv", data)
    assert ok, msg
    assert df.iloc[0]["name"] == "Çanta"


def test_decimal_comma_values_are_not_dropped():
    """Turkish/European CSV: ';' separator with ',' decimals. Values like '10,5'
    become NaN and the row is silently skipped."""
    data = "isim;en;boy;derinlik\nKutu;10,5;20;30\nKutu2;11;20;30\n"
    ok, msg, df = import_items("x.csv", data)
    assert ok, msg
    assert len(df) == 2, msg
    assert 10.5 in df["w"].tolist()


def test_prefixed_dimension_columns_without_name_column():
    """Columns 'Item Width/Item Height/Item Depth': the 'item' keyword of the
    *name* rule is checked first, so 'Item Width' becomes 'name' and 'w' is lost."""
    data = "SKU,Item Width,Item Height,Item Depth\nA1,10,20,30\n"
    ok, msg, df = import_items("x.csv", data)
    assert ok, msg
    assert df.iloc[0][["w", "h", "d"]].tolist() == [10, 20, 30]


# ───────────── validation ─────────────

def test_missing_columns_reported():
    ok, msg, df = import_items("x.csv", "name,w,h\nA,1,2\n")
    assert not ok
    assert "d" in msg and "Missing" in msg


def test_bins_missing_columns_reported():
    ok, msg, df = import_bins("x.csv", "w,h,x\n1,2,3\n")
    assert not ok and "d" in msg


def test_defaults_name_and_qty():
    ok, msg, df = import_items("x.csv", "w,h,d\n1,2,3\n4,5,6\n")
    assert ok
    assert list(df["name"]) == ["Item 1", "Item 2"]
    assert list(df["qty"]) == [1, 1]


def test_non_numeric_rows_dropped_and_counted():
    ok, msg, df = import_items("x.csv", "name,w,h,d,qty\nA,abc,2,3,1\nB,1,2,3,x\nC,1,,3,1\n")
    assert ok
    assert list(df["name"]) == ["B"]
    assert "2 rows skipped" in msg
    assert df.iloc[0]["qty"] == 1          # non-numeric qty silently becomes 1


def test_bins_non_numeric_rows_dropped():
    ok, msg, df = import_bins("x.csv", "w,h,d\n1,2,3\nx,2,3\n")
    assert ok and len(df) == 1 and "1 rows skipped" in msg


def test_header_only_csv_is_rejected_as_no_valid_rows():
    ok, msg, df = import_items("x.csv", "name,w,h,d,qty\n")
    assert not ok and msg.startswith("No valid rows to import") and len(df) == 0


@pytest.mark.parametrize("row", ["A,-10,20,30,1", "A,0,20,30,1", "A,10,0,30,1"])
def test_non_positive_dimensions_rejected(row):
    """validate_items_df accepts zero / negative sizes; they flow straight into
    the packer (where negative items are 'packed' and give negative utilisation)."""
    ok, msg, df = import_items("x.csv", "name,w,h,d,qty\n" + row + "\n")
    assert len(df) == 0 or not ok, f"invalid row accepted: {df.to_dict('records')} / {msg}"


@pytest.mark.parametrize("row", ["A,1,1,1,0", "A,1,1,1,-3"])
def test_non_positive_quantity_rejected(row):
    """qty <= 0 is accepted and the item then silently disappears in the packing
    loop (range(qty) is empty) without any message."""
    ok, msg, df = import_items("x.csv", "name,w,h,d,qty\n" + row + "\n")
    assert len(df) == 0 or not ok, f"invalid qty accepted: {df.to_dict('records')} / {msg}"


@pytest.mark.parametrize("row", ["-5,10,10", "0,10,10"])
def test_non_positive_bin_dimensions_rejected(row):
    ok, msg, df = import_bins("x.csv", "w,h,d\n" + row + "\n")
    assert len(df) == 0 or not ok, f"invalid bin accepted: {df.to_dict('records')} / {msg}"


def test_fractional_quantity_characterisation():
    """Characterisation (not a failure): qty 2.7 is truncated to 2 without notice."""
    ok, msg, df = import_items("x.csv", "name,w,h,d,qty\nA,1,1,1,2.7\n")
    assert ok and df.iloc[0]["qty"] == 2


# ───────────── XML specifics ─────────────

def test_xml_numeric_conversion():
    df = parse_uploaded_file(upload("x.xml", "<items><item><w>1.5</w><h>2</h><d>3.0</d></item></items>"))
    assert df.iloc[0]["w"] == 1.5 and df.iloc[0]["h"] == 2 and df.iloc[0]["d"] == 3


def test_xml_huge_number_does_not_crash_parser():
    """parse_xml: float('1e999') == inf and int(inf) raises OverflowError, which is
    not in the caught (ValueError, TypeError) tuple."""
    df = parse_uploaded_file(upload("x.xml", "<items><item><w>1e999</w><h>1</h><d>1</d></item></items>"))
    assert len(df) == 1


def test_xml_attribute_style_is_supported():
    ok, msg, df = import_items("x.xml", '<items><item name="a" w="10" h="20" d="30" qty="2"/></items>')
    assert ok, msg
    r = df.iloc[0]
    assert (r["name"], r["w"], r["h"], r["d"], r["qty"]) == ("a", 10, 20, 30, 2)


def test_xml_mixed_attributes_and_child_elements():
    ok, msg, df = import_items("x.xml", '<items><item name="a" w="1" h="2"><d>3</d><qty>4</qty></item></items>')
    assert ok, msg
    assert (df.iloc[0]["d"], df.iloc[0]["qty"]) == (3, 4)


def test_xml_namespaced_characterisation():
    """Characterisation: namespaced tags keep the '{uri}' prefix -> not recognised."""
    ok, msg, df = import_items("x.xml", '<items xmlns="urn:x"><item><w>1</w><h>2</h><d>3</d></item></items>')
    assert not ok


# ───────────── malformed input (must raise; app.py wraps in try/except) ─────────────

@pytest.mark.parametrize("name,data,exc", [
    ("bad.xml", "<items><item><w>1</w></item>", ET.ParseError),
    ("bad.json", "{not json", json.JSONDecodeError),
    ("bad.xlsx", b"this is not a zip", Exception),
    ("empty.csv", b"", pd.errors.EmptyDataError),
])
def test_malformed_files_raise(name, data, exc):
    with pytest.raises(exc):
        parse_uploaded_file(upload(name, data))


def test_garbage_csv_does_not_validate():
    ok, msg, df = import_items("g.csv", "hello world\nfoo\n")
    assert not ok


# ───────────── P1: parsing / validation behaviour ─────────────

def test_utf8_then_cp1254_fallback():
    for enc in ("utf-8", "cp1254"):
        ok, msg, df = import_items("x.csv", "isim,genişlik,yükseklik,derinlik\nÇanta,1,2,3\n".encode(enc))
        assert ok, (enc, msg)
        assert df.iloc[0]["name"] == "Çanta"


def test_separator_with_most_columns_wins():
    # commas appear inside a decimal-comma ';' file: ';' gives more columns
    ok, msg, df = import_items("x.csv", "name;w;h;d;qty\nA;1,5;2,5;3,5;2\n")
    assert ok, msg
    r = df.iloc[0]
    assert (r["w"], r["h"], r["d"], r["qty"]) == (1.5, 2.5, 3.5, 2)


def test_comma_separated_file_with_dot_decimals():
    ok, msg, df = import_items("x.csv", "name,w,h,d,qty\nA,1.5,2.5,3.5,2\n")
    assert ok and df.iloc[0]["w"] == 1.5


def test_to_number_accepts_decimal_comma():
    import pandas as pd
    out = APP["to_number"](pd.Series(["12,5", "3", "x", "1e999", "inf", " 7,25 "]))
    assert out.iloc[0] == 12.5 and out.iloc[1] == 3 and out.iloc[5] == 7.25
    assert out.iloc[2:5].isna().all()


@pytest.mark.parametrize("header", ["GENİŞLİK", "Genişlik", "GENISLIK", "genişlik"])
def test_turkish_width_header_variants(header):
    ok, msg, df = import_items("x.csv", f"name,{header},yükseklik,derinlik\nA,1,2,3\n")
    assert ok, msg
    assert (df.iloc[0]["w"], df.iloc[0]["h"], df.iloc[0]["d"]) == (1, 2, 3)


def test_boy_is_depth_when_separate_height_column_exists():
    ok, msg, df = import_items("x.csv", "name,en,yükseklik,boy\nA,1,2,3\n")
    assert ok, msg
    r = df.iloc[0]
    assert (r["w"], r["h"], r["d"]) == (1, 2, 3)


def test_boy_is_height_when_no_other_height_column():
    ok, msg, df = import_items("x.csv", "name,en,boy,derinlik\nA,1,2,3\n")
    assert ok, msg
    r = df.iloc[0]
    assert (r["w"], r["h"], r["d"]) == (1, 2, 3)


@pytest.mark.parametrize("header,col", [("Item Width", "w"), ("Item Height", "h"), ("Item Depth", "d")])
def test_dimension_keyword_beats_name_keyword(header, col):
    df = normalize_columns(pd.DataFrame({header: [1]}))
    assert col in df.columns and "name" not in df.columns


def test_xml_infinite_value_row_is_skipped_not_crash():
    ok, msg, df = import_items(
        "x.xml", "<items><item><w>1e999</w><h>1</h><d>1</d></item><item><w>1</w><h>1</h><d>1</d></item></items>")
    assert ok and len(df) == 1 and "skipped" in msg


def test_all_rows_infinite_gives_no_valid_rows():
    ok, msg, df = import_items("x.xml", "<items><item><w>1e999</w><h>1</h><d>1</d></item></items>")
    assert not ok and msg.startswith("No valid rows to import")


@pytest.mark.parametrize("row", ["A,10,10,10,501", "A,10,10,10,0", "A,inf,1,1,1", "A,nan,1,1,1"])
def test_invalid_rows_give_no_valid_rows(row):
    ok, msg, df = import_items("x.csv", "name,w,h,d,qty\n" + row + "\n")
    assert not ok


def test_qty_500_boundary_accepted_and_501_rejected():
    ok, msg, df = import_items("x.csv", "name,w,h,d,qty\nA,1,1,1,500\nB,1,1,1,501\nC,1,1,1,1\n")
    assert ok and list(df["name"]) == ["A", "C"] and "1 rows rejected" in msg


def test_header_only_bins_csv_rejected():
    ok, msg, df = import_bins("x.csv", "w,h,d\n")
    assert not ok and msg.startswith("No valid rows to import")


def test_bins_non_positive_rows_rejected_but_valid_ones_kept():
    ok, msg, df = import_bins("x.csv", "w,h,d\n-1,2,3\n4,5,6\n")
    assert ok and len(df) == 1 and df.iloc[0]["w"] == 4


def test_xls_read_with_xlrd():
    import xlrd  # noqa: F401  (must be installed; requirements.txt lists it)
    assert "xlrd" in open(os.path.join(os.path.dirname(EXAMPLES), "requirements.txt")).read()


def test_short_turkish_headers_with_unit_suffix():
    """Regression: 'En (cm)' / 'Boy (cm)' were not recognised because the short
    names only match exactly and the unit hint broke the exact match."""
    data = ("Ürün Adı;En (cm);Boy (cm);Yükseklik (cm);Adet;Ağırlık (kg)\n"
            "Buzdolabı;70;75;185;1;90\nMikrodalga;50;40;30;2;15,5\n").encode("cp1254")
    ok, msg, df = import_items("x.csv", data)
    assert ok, msg
    first = df.iloc[0]
    assert (first.w, first.h, first.d, first.weight) == (70, 185, 75, 90)   # boy = depth here
    assert df.iloc[1].weight == 15.5
    # without a height column, 'Boy (cm)' is the height
    ok, msg, df = import_items("x.csv", "isim,En_cm,Boy_cm,Derinlik [cm]\nA,1,2,3\n")
    assert ok, msg
    assert (df.iloc[0].w, df.iloc[0].h, df.iloc[0].d) == (1, 2, 3)
