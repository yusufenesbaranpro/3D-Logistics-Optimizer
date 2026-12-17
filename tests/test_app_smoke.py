"""End-to-end smoke tests of app.py with streamlit.testing.v1.AppTest."""
import os
import re

import pytest
from streamlit.testing.v1 import AppTest

from conftest import APP_PATH, EXAMPLES, ROOT_CSV, Bin, Item, Packer, requires_root_csv

TIMEOUT = 120


def new_app():
    at = AppTest.from_file(APP_PATH, default_timeout=TIMEOUT)
    at.run()
    assert not at.exception, at.exception
    return at


def btn(at, label):
    matches = [b for b in at.button if label in b.label]
    assert matches, f"button {label!r} not found in {[b.label for b in at.button]}"
    return matches[0]


def run_opt(at):
    btn(at, "RUN OPTIMIZATION").click().run()
    assert not at.exception, at.exception


def metrics_by_tab(at):
    m = [(x.label, x.value) for x in at.metric]
    out = []
    # Each result tab shows 4 metrics: items, utilisation, volume, load (kg)
    for k in range(0, len(m), 4):
        out.append({"packed": int(m[k][1]), "util": float(m[k + 1][1].rstrip("%")),
                    "vol": float(m[k + 2][1].replace(",", "")),
                    "load": float(m[k + 3][1].split("/")[0].replace(",", ""))})
    return out


def unfit_count(at):
    for e in at.error:
        if "could not be packed" in e.value:
            return int(re.search(r"(\d+) item", e.value).group(1))
    return 0


def uploader_key(at, kind):
    n = at.session_state[f"{kind}_upload_n"] if f"{kind}_upload_n" in at.session_state else 0
    return f"{kind}_uploader_{n}"


def upload_items(at, name, data, mode="Replace all items"):
    at.file_uploader(key=uploader_key(at, "items")).upload(name, data)
    at.run()
    assert not at.exception, at.exception
    if not any("Import Items" in b.label for b in at.button):
        return False
    at.radio(key="items_import_mode").set_value(mode)
    btn(at, "Import Items").click().run()
    assert not at.exception, at.exception
    return True


def upload_bins(at, name, data, mode="Replace all containers"):
    at.file_uploader(key=uploader_key(at, "bins")).upload(name, data)
    at.run()
    assert not at.exception, at.exception
    if not any("Import Containers" in b.label for b in at.button):
        return False
    at.radio(key="bins_import_mode").set_value(mode)
    btn(at, "Import Containers").click().run()
    assert not at.exception, at.exception
    return True


def expected_packing(at):
    """Re-run the packer independently with the app's session state."""
    ss = at.session_state
    p = Packer()
    if ss.bins:
        for i, b in enumerate(ss.bins):
            p.add_bin(Bin(f"Container {i+1}", b["w"], b["h"], b["d"]))
    else:
        for i in range(5):
            p.add_bin(Bin(f"Container {i+1}", at.number_input(key="bin_w").value,
                          at.number_input(key="bin_h").value, at.number_input(key="bin_d").value))
    for it in ss.cargo_items:
        for _ in range(it["qty"]):
            p.add_item(Item(it["name"], it["w"], it["h"], it["d"]))
    p.pack(bigger_first=True)
    return p


def used(p):
    return [b for b in p.bins if b.items]


def assert_results_consistent(at):
    p = expected_packing(at)
    got = metrics_by_tab(at)
    ub = used(p)
    assert [t.label for t in at.tabs] == [f"📦 {b.name}" for b in ub]
    assert len(got) == len(ub)
    for g, b in zip(got, ub):
        assert g["packed"] == len(b.items)
        util = sum(i.get_volume() for i in b.items) / b.get_volume() * 100
        assert g["util"] == pytest.approx(util, abs=0.051)
        assert 0 <= g["util"] <= 100
        assert g["vol"] == pytest.approx(b.get_volume(), abs=0.5)
    total_requested = sum(int(i["qty"]) for i in at.session_state.cargo_items)
    assert sum(g["packed"] for g in got) + unfit_count(at) == total_requested
    return got


# ───────────── tests ─────────────

def test_initial_render():
    at = new_app()
    assert "3D LOGISTICS OPTIMIZER" in at.title[0].value
    assert {"🚀 RUN OPTIMIZATION", "➕ Add Container", "➕ Add Item", "🗑️ Clear All"} <= {b.label for b in at.button}
    assert len(at.session_state.cargo_items) == 2
    assert at.session_state.bins == []


def test_run_with_defaults():
    at = new_app()
    run_opt(at)
    got = assert_results_consistent(at)
    assert len(got) == 1          # only containers that received items get a tab
    assert any("4 of 5 containers used" in c.value or "of 5 containers used" in c.value for c in at.caption)
    assert sum(g["packed"] for g in got) == 8
    assert got[0]["util"] == pytest.approx((3 * 8000 + 5 * 3000) / 250000 * 100, abs=0.051)


def test_sidebar_add_bin_and_item():
    at = new_app()
    at.number_input(key="bin_w").set_value(40.0)
    at.number_input(key="bin_h").set_value(40.0)
    at.number_input(key="bin_d").set_value(40.0)
    btn(at, "Add Container").click().run()
    assert at.session_state.bins == [{"w": 40.0, "h": 40.0, "d": 40.0, "max_weight": 0.0}]
    at.text_input[0].set_value("Pallet")
    btn(at, "Add Item").click().run()
    assert at.session_state.cargo_items[-1]["name"] == "Pallet"
    run_opt(at)
    got = assert_results_consistent(at)
    assert len(got) == 1


def test_clear_all_then_run():
    at = new_app()
    btn(at, "Clear All").click().run()
    assert not at.exception
    assert at.session_state.cargo_items == [] and at.session_state.bins == []
    run_opt(at)
    got = assert_results_consistent(at)
    assert all(g["packed"] == 0 for g in got)


def test_import_sample_items_replace_and_run():
    at = new_app()
    assert upload_items(at, "sample_items.csv", open(os.path.join(EXAMPLES, "sample_items.csv"), "rb").read())
    assert len(at.session_state.cargo_items) == 6
    run_opt(at)
    assert_results_consistent(at)


def test_import_sample_items_xml_append():
    at = new_app()
    assert upload_items(at, "sample_items.xml", open(os.path.join(EXAMPLES, "sample_items.xml"), "rb").read(),
                        mode="Append to existing items")
    assert len(at.session_state.cargo_items) == 2 + 3
    run_opt(at)
    assert_results_consistent(at)


def test_import_sample_bins_and_run():
    at = new_app()
    assert upload_bins(at, "sample_bins.csv", open(os.path.join(EXAMPLES, "sample_bins.csv"), "rb").read())
    assert len(at.session_state.bins) == 2
    run_opt(at)
    assert_results_consistent(at)
    # Tabs follow the order in which the containers were added
    numbers = [int(t.label.split()[-1]) for t in at.tabs]
    assert numbers == sorted(numbers), [t.label for t in at.tabs]


@requires_root_csv
def test_import_root_furniture_csv_and_run():
    at = new_app()
    assert upload_items(at, os.path.basename(ROOT_CSV), open(ROOT_CSV, "rb").read())
    assert sum(i["qty"] for i in at.session_state.cargo_items) == 34
    run_opt(at)
    assert_results_consistent(at)
    assert unfit_count(at) > 0      # 185 cm fridge cannot fit a 100x50x50 default bin


@pytest.mark.parametrize("name,data", [
    ("bad.xml", b"<items><item><w>1</w></item>"),
    ("bad.json", b"{not json"),
    ("bad.xlsx", b"not a zip"),
    ("empty.csv", b""),
    ("missing.csv", b"name,w,h\nA,1,2\n"),
    ("inf.xml", b"<items><item><w>1e999</w><h>1</h><d>1</d></item></items>"),
    ("header_only.csv", b"name,w,h,d,qty\n"),
])
def test_bad_uploads_show_error_not_crash(name, data):
    at = new_app()
    at.file_uploader(key=uploader_key(at, "items")).upload(name, data)
    at.run()
    assert not at.exception, at.exception
    assert at.error, "no error message shown to the user"
    print(f"\n[{name}] -> {at.error[0].value}")


def test_blank_item_name_cell_runs():
    at = new_app()
    assert upload_items(at, "x.csv", b"name,w,h,d,qty\n,10,10,10,2\nB,5,5,5,1\n")
    run_opt(at)
    assert_results_consistent(at)


def test_cp1254_turkish_file_imports():
    """cp1254-encoded file with Turkish headers (GENISLIK etc.) now imports."""
    at = new_app()
    data = "isim;GENİŞLİK;yükseklik;derinlik\nÇanta;1,5;2;3\n".encode("cp1254")
    assert upload_items(at, "tr.csv", data)
    it = at.session_state.cargo_items[0]
    assert it["name"] == "Çanta" and it["w"] == 1.5 and it["h"] == 2 and it["d"] == 3


def test_negative_dimension_rejected_at_import():
    """Fixed: non-positive dimensions are rejected with a message and cannot be imported."""
    at = new_app()
    at.file_uploader(key=uploader_key(at, "items")).upload("neg.csv", b"name,w,h,d,qty\nGhost,-100,50,50,3\n")
    at.run()
    assert not at.exception
    assert any("No valid rows" in e.value for e in at.error)
    assert not any("Import Items" in b.label for b in at.button)
    assert len(at.session_state.cargo_items) == 2


def test_invalid_quantity_rows_rejected_at_import():
    at = new_app()
    for q in ("-2", "0", "501"):
        at.file_uploader(key=uploader_key(at, "items")).upload("q.csv", f"name,w,h,d,qty\nA,10,10,10,{q}\n".encode())
        at.run()
        assert not at.exception
        assert any("No valid rows" in e.value for e in at.error), q
        assert not any("Import Items" in b.label for b in at.button)


def test_mixed_valid_and_invalid_rows_reports_rejected():
    at = new_app()
    at.file_uploader(key=uploader_key(at, "items")).upload("m.csv", b"name,w,h,d,qty\nA,10,10,10,1\nB,-1,5,5,1\nC,5,5,5,501\n")
    at.run()
    assert any("2 rows rejected" in s.value for s in at.success)


def test_import_twice_is_prevented_and_flash_shown():
    """After a successful import the uploader is reset (new key): the Import button
    disappears, the same rows cannot be appended again, and a one-shot flash is shown."""
    at = new_app()
    data = open(os.path.join(EXAMPLES, "sample_items.csv"), "rb").read()
    k0 = uploader_key(at, "items")
    assert k0 == "items_uploader_0"
    assert upload_items(at, "sample_items.csv", data, mode="Append to existing items")
    n1 = len(at.session_state.cargo_items)
    assert n1 == 2 + 6
    assert uploader_key(at, "items") == "items_uploader_1"
    assert not any("Import Items" in b.label for b in at.button), "Import button still visible"
    assert at.file_uploader(key="items_uploader_1").value is None
    assert any("6 items imported!" in s.value for s in at.success)
    at.run()   # any later rerun: flash is one-shot
    assert not any("imported!" in s.value for s in at.success)
    assert len(at.session_state.cargo_items) == n1


def test_bins_import_twice_prevented_and_flash():
    at = new_app()
    data = open(os.path.join(EXAMPLES, "sample_bins.csv"), "rb").read()
    assert upload_bins(at, "sample_bins.csv", data, mode="Append to existing containers")
    assert len(at.session_state.bins) == 2
    assert uploader_key(at, "bins") == "bins_uploader_1"
    assert not any("Import Containers" in b.label for b in at.button)
    assert any("2 containers imported!" in s.value for s in at.success)
    # a second import with the same file is a fresh upload, not a re-click
    assert upload_bins(at, "sample_bins.csv", data, mode="Append to existing containers")
    assert len(at.session_state.bins) == 4
    assert uploader_key(at, "bins") == "bins_uploader_2"


def test_add_container_message_and_quantity_max():
    at = new_app()
    btn(at, "Add Container").click().run()
    assert any("Container added." in s.value for s in at.success)
    assert len(at.session_state.bins) == 1
    qty = [n for n in at.number_input if n.label == "Quantity"][0]
    assert qty.max == 500


def test_results_persist_after_widget_change_with_stale_warning():
    at = new_app()
    run_opt(at)
    before = metrics_by_tab(at)
    assert before and not any("Inputs have changed" in w.value for w in at.warning)
    at.number_input(key="bin_w").set_value(77.0).run()
    assert not at.exception
    assert "pack_result" in at.session_state
    assert metrics_by_tab(at) == before, "results disappeared after a widget change"
    assert any("Inputs have changed since this result was computed" in w.value for w in at.warning)
    run_opt(at)
    assert not any("Inputs have changed" in w.value for w in at.warning)


def test_clear_all_drops_stale_result():
    at = new_app()
    run_opt(at)
    btn(at, "Clear All").click().run()
    assert "pack_result" not in at.session_state or at.session_state.pack_result is None
    assert not at.tabs


def test_only_used_containers_get_tabs_in_insertion_order():
    at = new_app()
    for dims in ((10, 10, 10), (40, 40, 40), (20, 20, 20)):   # not sorted by volume
        at.number_input(key="bin_w").set_value(float(dims[0]))
        at.number_input(key="bin_h").set_value(float(dims[1]))
        at.number_input(key="bin_d").set_value(float(dims[2]))
        btn(at, "Add Container").click().run()
    assert len(at.session_state.bins) == 3
    at.session_state.cargo_items = [{"name": "X", "w": 15.0, "h": 15.0, "d": 15.0, "qty": 1}]
    run_opt(at)
    # 15^3 cannot enter Container 1 (10^3); smallest-fit is Container 3 (20^3); Container 2 stays empty
    assert [t.label for t in at.tabs] == ["📦 Container 3"]
    assert any("1 of 3 containers used; 2 empty containers hidden." in c.value for c in at.caption)


def test_tabs_follow_bin_insertion_order_when_several_used():
    at = new_app()
    for dims in ((30, 30, 30), (10, 10, 10)):
        at.number_input(key="bin_w").set_value(float(dims[0]))
        at.number_input(key="bin_h").set_value(float(dims[1]))
        at.number_input(key="bin_d").set_value(float(dims[2]))
        btn(at, "Add Container").click().run()
    at.session_state.cargo_items = [{"name": "A", "w": 25.0, "h": 25.0, "d": 25.0, "qty": 1},
                                    {"name": "B", "w": 5.0, "h": 5.0, "d": 5.0, "qty": 1}]
    run_opt(at)
    assert [t.label for t in at.tabs] == ["📦 Container 1", "📦 Container 2"]


def test_no_items_placed_warning_and_singular_unfit_message():
    at = new_app()
    at.session_state.cargo_items = [{"name": "Huge", "w": 999.0, "h": 999.0, "d": 999.0, "qty": 1}]
    run_opt(at)
    assert any("No items could be placed in any container." in w.value for w in at.warning)
    assert not at.tabs
    assert any("1 item could not be packed into any container." in e.value for e in at.error)
    at.session_state.cargo_items = [{"name": "Huge", "w": 999.0, "h": 999.0, "d": 999.0, "qty": 3}]
    run_opt(at)
    assert any("3 items could not be packed into any container." in e.value for e in at.error)


def test_total_item_cap_1000_blocks_run():
    at = new_app()
    at.session_state.cargo_items = [{"name": "c", "w": 1.0, "h": 1.0, "d": 1.0, "qty": 500},
                                    {"name": "d", "w": 1.0, "h": 1.0, "d": 1.0, "qty": 501}]
    run_opt(at)
    assert any("Too many items" in e.value for e in at.error)
    assert "pack_result" not in at.session_state or at.session_state.pack_result is None
    assert not at.tabs


def test_total_item_cap_1000_exact_is_allowed():
    at = new_app()
    at.session_state.cargo_items = [{"name": "c", "w": 1.0, "h": 1.0, "d": 1.0, "qty": 500},
                                    {"name": "d", "w": 1.0, "h": 1.0, "d": 1.0, "qty": 500}]
    run_opt(at)
    assert not any("Too many items" in e.value for e in at.error)
    assert at.session_state.pack_result is not None


def test_identical_bins_render_minimal_repro():
    """Regression: two bins with identical contents used to make st.plotly_chart()
    (without a `key`) raise StreamlitDuplicateElementId."""
    at = new_app()
    assert upload_items(at, "x.csv", b"name,w,h,d,qty\nPallet,100,50,50,2\n")
    btn(at, "RUN OPTIMIZATION").click().run()
    assert not at.exception, at.exception[0].message[:200]
