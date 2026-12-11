"""Import and export, including hostile files."""

import io

import openpyxl
import pytest
from openpyxl import Workbook

from bot import schema as S
from bot import scoring, transfer

from .conftest import approved_professor

W = scoring.Weights()


def make_xlsx(rows, sheet="Master's", header_row=2):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    for _ in range(header_row - 1):
        ws.append([])
    cols = [
        S.COL_COUNTRY,
        S.COL_UNIVERSITY,
        S.COL_NAME,
        S.COL_EMAIL,
        S.COL_FIT,
        S.COL_CONTACTED,
        S.COL_CONTACT_DATE,
        S.COL_NOTES,
        S.COL_SELECTED,
        S.COL_AREA,
    ]
    ws.append(cols)
    for r in rows:
        ws.append([r.get(c) for c in cols])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def test_export_roundtrips_through_import(repo, admin, alice, bob):
    pid = await approved_professor(repo, admin, name="Dr. Ada Lovelace", uni="Uni X", country="Germany")
    tid, _ = await repo.track(alice.id, pid, "M")
    await repo.update_tracking(
        alice.id,
        tid,
        {
            S.COL_NOTES: '=HYPERLINK("http://evil")',
            S.COL_FIT: "8.5",
            S.COL_CONTACTED: "Yes",
            S.COL_CONTACT_DATE: "2026-12-01",
        },
    )
    blob = transfer.export_xlsx(await repo.list_trackings(alice.id, W))
    # formulas must be stored as text, never evaluated
    ws = openpyxl.load_workbook(io.BytesIO(blob))["Master's"]
    notes_cell = [c for c in ws[3] if isinstance(c.value, str) and "HYPERLINK" in c.value][0]
    assert notes_cell.data_type == "s"
    # bob imports alice's export: he links to the shared professor and gets alice's private values as HIS own copy
    rows = transfer.parse_file("export.xlsx", blob)
    report = await transfer.apply_import(repo, bob, rows, pending_cap=50)
    assert report.linked == 1 and report.submitted == 0 and not report.skipped
    mine = await repo.list_trackings(bob.id, W)
    assert len(mine) == 1 and mine[0].get(S.COL_FIT) == "8.5" and mine[0].pid == pid


async def test_import_creates_pending_entries_visible_only_to_importer(repo, alice, bob):
    data = make_xlsx(
        [
            {
                S.COL_COUNTRY: "Spain",
                S.COL_UNIVERSITY: "Uni Nova",
                S.COL_NAME: "Dr. New Person",
                S.COL_EMAIL: "new@nova.es",
                S.COL_FIT: 7,
                S.COL_NOTES: "my note",
            }
        ]
    )
    report = await transfer.apply_import(repo, alice, transfer.parse_file("a.xlsx", data), pending_cap=50)
    assert report.submitted == 1
    assert await repo.queue_count() == 1
    assert await repo.search_professors(bob.id, "new person") == []
    prof = (await repo.list_trackings(alice.id, W))[0]
    assert prof.get(S.COL_NOTES) == "my note" and prof.get(S.COL_EMAIL) == "new@nova.es"
    view = await repo.get_catalog_professor(bob.id, prof.pid)
    assert view is None


async def test_import_is_idempotent_and_refreshes(repo, admin, alice):
    await approved_professor(repo, admin, name="Dr. Ada Lovelace", uni="Uni X", country="Germany")
    row = {S.COL_UNIVERSITY: "uni x", S.COL_NAME: "ada lovelace", S.COL_CONTACTED: "Yes"}
    first = await transfer.apply_import(repo, alice, transfer.parse_file("a.xlsx", make_xlsx([row])), 50)
    second = await transfer.apply_import(repo, alice, transfer.parse_file("a.xlsx", make_xlsx([row])), 50)
    assert first.linked == 1 and second.updated == 1 and second.linked == 0
    assert len(await repo.list_trackings(alice.id, W)) == 1


async def test_import_drops_invalid_private_values_and_skips_bad_rows(repo, admin, alice):
    await approved_professor(repo, admin)
    rows = [
        {
            S.COL_UNIVERSITY: "Uni X",
            S.COL_NAME: "Dr. Ada Lovelace",
            S.COL_FIT: 99,
            S.COL_SELECTED: "Definitely",
            S.COL_CONTACT_DATE: "not a date",
            S.COL_CONTACTED: "Yes",
        },
        {S.COL_UNIVERSITY: "", S.COL_NAME: "No Uni"},
    ]
    report = await transfer.apply_import(repo, alice, transfer.parse_file("a.xlsx", make_xlsx(rows)), 50)
    assert report.linked == 1 and len(report.skipped) == 1
    p = (await repo.list_trackings(alice.id, W))[0]
    assert (
        p.get(S.COL_CONTACTED) == "Yes" and p.get(S.COL_FIT) == "" and p.get(S.COL_SELECTED) == "Not Reviewed"
    )


async def test_import_respects_pending_cap(repo, alice):
    rows = [{S.COL_UNIVERSITY: "Uni Cap", S.COL_NAME: f"Prof {i}", S.COL_COUNTRY: "Peru"} for i in range(5)]
    report = await transfer.apply_import(
        repo, alice, transfer.parse_file("a.xlsx", make_xlsx(rows)), pending_cap=3
    )
    assert report.submitted == 2 and len(report.skipped) == 3  # the university also counts as pending


def test_csv_import_and_export_roundtrip_is_formula_safe():
    csv_bytes = b"Country,University,Professor Name,Notes\nChile,Uni C,Prof C,=1+1\n"
    rows = transfer.parse_file("phd-list.csv", csv_bytes)
    assert rows[0].track == "D" and rows[0].data[S.COL_NAME] == "Prof C"
    from bot.models import Professor

    out = transfer.export_csv([Professor("M", 1, {S.COL_NAME: "x", S.COL_NOTES: "=1+1"})]).decode("utf-8-sig")
    assert "'=1+1" in out


def test_bad_files_are_rejected_with_clear_errors():
    with pytest.raises(ValueError, match="xlsx or .csv"):
        transfer.parse_file("x.pdf", b"%PDF")
    with pytest.raises(ValueError, match="could not read"):
        transfer.parse_file("x.xlsx", b"not a zip")
    with pytest.raises(ValueError, match="too large"):
        transfer.parse_file("x.csv", b"a" * (transfer.MAX_BYTES + 1))
    with pytest.raises(ValueError, match="Daneshvar format"):
        transfer.parse_file("x.xlsx", make_xlsx([], sheet="Random"))
    many = make_xlsx([{S.COL_UNIVERSITY: "U", S.COL_NAME: f"P{i}"} for i in range(transfer.MAX_ROWS + 1)])
    with pytest.raises(ValueError, match="more than"):
        transfer.parse_file("x.xlsx", many)
