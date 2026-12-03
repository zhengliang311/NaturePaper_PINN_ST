"""Local unit tests for Stage S0 Wave-1 scripts (pure offline synthetic fixtures)."""

from __future__ import annotations

import io
from pathlib import Path
import sys
import zipfile

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts" / "remote" / "v3_s0"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import s0_ingest_austin_madrid as m_t1
import s0_ingest_udot_bangkok_traffident as m_t2
import s0_songdo_range_extract_and_inspect as m_sd


def _make_sample_songdo_csv(times: list[str], drone_id: str = "1") -> bytes:
    header = ",".join(m_sd.EXPECTED_FIELDS)
    lines = [header]
    for i, t in enumerate(times):
        lines.append(
            f"{i+1},{t},{drone_id},100.0,200.0,167000.{i},432000.{i},37.38,126.65,"
            f"4.5,1.8,Car,10.5,0.1,S1,1,1"
        )
    return ("\n".join(lines) + "\n").encode("utf-8")


def test_songdo_zip_range_parse_inflate_crc_and_inspect(tmp_path: Path):
    zpath = tmp_path / "2022-10-05_A.zip"
    am3_bytes = _make_sample_songdo_csv(["08:00:01.100", "08:00:02.200", "08:00:05.000"], drone_id="1")
    am4_bytes = _make_sample_songdo_csv(["09:10:00.500", "09:10:01.500"], drone_id="2")

    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("2022-10-05_A_AM1.csv", b"dummy,ignored\n1,2\n")
        zf.writestr("2022-10-05_A_AM3.csv", am3_bytes)
        zf.writestr("2022-10-05_A_AM4.csv", am4_bytes)

    raw_zip = zpath.read_bytes()
    cd = m_sd.parse_zip_central_directory_from_tail(raw_zip[-65557:], len(raw_zip))
    assert "2022-10-05_A_AM3.csv" in cd
    assert "2022-10-05_A_AM4.csv" in cd

    meta = cd["2022-10-05_A_AM3.csv"]
    lh_off = meta["local_header_offset"]
    data_start = m_sd.parse_local_header_data_offset(raw_zip[lh_off : lh_off + 30], lh_off)
    comp_slice = raw_zip[data_start : data_start + meta["compressed_bytes"]]

    part = tmp_path / "am3.deflate.part"
    part.write_bytes(comp_slice)
    csv_out = tmp_path / "2022-10-05_A_AM3.csv"
    ver = m_sd.inflate_and_verify(
        part,
        csv_out,
        method=meta["method"],
        expected_crc32=meta["crc32"],
        expected_uncompressed=meta["uncompressed_bytes"],
    )
    assert ver["verified"] is True
    assert csv_out.read_bytes() == am3_bytes

    # Verify CRC32 catches corruption
    bad_out = tmp_path / "bad.csv"
    with pytest.raises(ValueError, match="Integrity check failed"):
        m_sd.inflate_and_verify(
            part,
            bad_out,
            method=meta["method"],
            expected_crc32=(meta["crc32"] ^ 0xFF),
            expected_uncompressed=meta["uncompressed_bytes"],
        )
    assert not bad_out.exists()

    insp, bins_a = m_sd.inspect_verified_csv(csv_out, "2022-10-05_A_AM3.csv")
    assert insp["status"] == "READ_COMPLETE"
    assert insp["rows"] == 3
    assert insp["union_presence_seconds"] == 3
    assert insp["union_presence_runs"] == [[28801, 28803], [28805, 28806]]

    # Test overlap computation
    bins_b = bytearray(86400)
    bins_b[28802] = 1
    bins_b[28805] = 1
    ov = m_sd.compute_session_overlap({
        "2022-10-05_A_AM3.csv": bins_a,
        "2022-10-05_B_AM3.csv": bins_b,
    })
    assert ov["AM3"]["pairwise_overlap"]["A_B"]["overlap_seconds"] == 2


def test_austin_madrid_helpers_and_csv_inspector(tmp_path: Path):
    # Austin downtown ~111 m per 0.001 deg lat
    d = m_t1.haversine_m(30.2672, -97.7431, 30.2682, -97.7431)
    assert 105.0 <= d <= 115.0

    assert m_t1.parse_iso_dt("2024-10-05T14:30:00.000") is not None
    assert m_t1.parse_iso_dt("05/10/2024 14:30:00") is not None

    res = [
        {"url": "https://datos.madrid.es/egob/catalogo/test-2022.csv", "title": "2022"},
        {"url": "https://datos.madrid.es/egob/catalogo/test-2024.csv", "title": "2024"},
        {"url": "https://datos.madrid.es/egob/catalogo/test-2024.xlsx", "title": "2024"},
    ]
    best = m_t1.pick_best_madrid_resource(res, (".csv", ".xlsx"), ("2024", "2023"))
    assert best is not None and best["url"].endswith("test-2024.csv")

    csv_file = tmp_path / "madrid_sample.csv"
    csv_file.write_text(
        "id;fecha;tipo_elem;intensidad;ocupacion;carga;vmed\n"
        "1001;2024-10-01 08:00:00;URB;420;12;35;0\n"
        "1002;2024-10-01 08:15:00;M30;1800;18;45;78\n",
        encoding="utf-8",
    )
    info = m_t1.inspect_csv_table_quick(csv_file)
    assert info["delimiter"] == ";"
    assert info["scanned_rows"] == 2
    assert info["tipo_counts_top15"] == {"URB": 1, "M30": 1}

    udot_stream = io.StringIO("SignalID,Timestamp,EventCode,EventParam\n7101,2022-05-01 08:00:00.1,1,2\n")
    u_info = m_t2.inspect_csv_stream(udot_stream)
    assert u_info["scanned_rows"] == 1
    assert "7101" in u_info["sample_unique_values"]["SignalID"]
