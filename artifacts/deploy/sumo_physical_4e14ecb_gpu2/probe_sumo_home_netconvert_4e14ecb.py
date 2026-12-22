from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


sys.dont_write_bytecode = True
SUMO_HOME = Path(
    "/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo"
)
NETCONVERT = SUMO_HOME / "bin" / "netconvert"
SOURCE = Path(
    "/home/erzhu419/NaturePaper_PINN_ST_runs/"
    "sumo_physical_4e14ecbd270_20260920_r2/source"
)
PROBE_PARENT = Path(
    "/home/erzhu419/NaturePaper_PINN_ST_runs/"
    "sumo_physical_4e14ecbd270_20260920_r2"
)

required = {
    "bin/netconvert": NETCONVERT.is_file() and os.access(NETCONVERT, os.X_OK),
    "tools": (SUMO_HOME / "tools").is_dir(),
    "tools/sumolib": (SUMO_HOME / "tools" / "sumolib").is_dir(),
    "data": (SUMO_HOME / "data").is_dir(),
    "data/xsd/net_file.xsd": (SUMO_HOME / "data" / "xsd" / "net_file.xsd").is_file(),
    "data/typemap": (SUMO_HOME / "data" / "typemap").is_dir(),
}
if not all(required.values()):
    print(
        json.dumps(
            {
                "status": "INVALID_SUMO_HOME_STOP",
                "sumo_home": str(SUMO_HOME),
                "required_structure": required,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    raise SystemExit(2)

sys.path.insert(0, str(SOURCE / "src"))
from cascade_pinn.sumo import event_propagation_physical_recalibration_v01 as design  # noqa: E402


environment = dict(os.environ)
environment["SUMO_HOME"] = str(SUMO_HOME)

with tempfile.TemporaryDirectory(
    prefix="sumo-home-netconvert-probe-4e14ecb-", dir=PROBE_PARENT
) as temporary:
    directory = Path(temporary)
    for name, content in design.network_plain_xml_assets(0.5).items():
        (directory / name).write_text(content, encoding="utf-8", newline="\n")

    completed = subprocess.run(
        [
            str(NETCONVERT),
            "--node-files",
            "nodes.nod.xml",
            "--edge-files",
            "edges.edg.xml",
            "--connection-files",
            "connections.con.xml",
            "--tllogic-files",
            "tls.tll.xml",
            "--output-file",
            "network.net.xml",
            "--no-turnarounds",
            "true",
            "--no-internal-links",
            "true",
        ],
        cwd=directory,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    combined_lines = [
        line
        for text in (completed.stdout, completed.stderr)
        for line in text.replace("\r\n", "\n").replace("\r", "\n").splitlines()
        if line.strip()
    ]
    warnings = [line for line in combined_lines if "warning" in line.lower()]
    network_path = directory / "network.net.xml"
    structure: dict[str, object] = {}
    consistent = False
    if completed.returncode == 0 and network_path.is_file():
        root = ET.parse(network_path).getroot()
        junction_a = next(
            (row for row in root.findall("junction") if row.attrib.get("id") == "A"),
            None,
        )
        merge_rows = [
            row
            for row in root.findall("connection")
            if row.attrib.get("from") in {"SOURCE", "RETURN_IN"}
            and row.attrib.get("to") == "UPSTREAM"
        ]
        controlled_rows = sorted(
            (
                row.attrib.get("from"),
                row.attrib.get("to"),
                row.attrib.get("linkIndex"),
            )
            for row in root.findall("connection")
            if row.attrib.get("tl") == "C"
        )
        tls_states = [
            row.attrib.get("state")
            for logic in root.findall("tlLogic")
            if logic.attrib.get("id") == "C"
            for row in logic.findall("phase")
        ]
        internal_edges = [
            row.attrib.get("id")
            for row in root.findall("edge")
            if row.attrib.get("function") == "internal"
            or row.attrib.get("id", "").startswith(":")
        ]
        lengths = {
            row.attrib["id"]: float(row.attrib["length"])
            for row in root.findall("edge")
            if row.attrib.get("id")
            in {
                "SOURCE",
                "UPSTREAM",
                "DOWNSTREAM",
                "RETURN_OUT",
                "RETURN_IN",
                "PRIMARY_EXIT",
            }
        }
        structure = {
            "junction_A_type": junction_a.attrib.get("type") if junction_a is not None else None,
            "merge_connections": [
                {
                    "from": row.attrib.get("from"),
                    "to": row.attrib.get("to"),
                    "toLane": row.attrib.get("toLane"),
                    "visibility": row.attrib.get("visibility"),
                    "state": row.attrib.get("state"),
                }
                for row in merge_rows
            ],
            "controlled_links": controlled_rows,
            "tls_states": tls_states,
            "internal_edge_count": len(internal_edges),
            "edge_lengths_m": lengths,
            "network_file_bytes": network_path.stat().st_size,
        }
        consistent = all(
            (
                junction_a is not None and junction_a.attrib.get("type") == "zipper",
                len(merge_rows) == 2,
                all(row.attrib.get("toLane") == "0" for row in merge_rows),
                all(float(row.attrib.get("visibility", "nan")) == 50.0 for row in merge_rows),
                all(row.attrib.get("state") == "Z" for row in merge_rows),
                controlled_rows
                == [
                    ("DOWNSTREAM", "PRIMARY_EXIT", "1"),
                    ("DOWNSTREAM", "RETURN_OUT", "0"),
                ],
                tls_states == ["GG", "Gy", "Gr"],
                not internal_edges,
                lengths
                == {
                    "SOURCE": 100.0,
                    "UPSTREAM": 100.0,
                    "DOWNSTREAM": 100.0,
                    "RETURN_OUT": 50.0,
                    "RETURN_IN": 50.0,
                    "PRIMARY_EXIT": 100.0,
                },
            )
        )

    report = {
        "status": (
            "SUMO_HOME_NETCONVERT_PROBE_PASSED"
            if completed.returncode == 0 and not warnings and consistent
            else "SUMO_HOME_NETCONVERT_PROBE_FAILED"
        ),
        "source_revision": "4e14ecbd270f3f261ea4da0c29866a74d1cb419d",
        "sumo_home": str(SUMO_HOME),
        "required_structure": required,
        "environment_override": {"SUMO_HOME": str(SUMO_HOME)},
        "traffic_started": False,
        "netconvert_invocation_count": 1,
        "netconvert_return_code": completed.returncode,
        "diagnostic_lines": combined_lines,
        "warning_count": len(warnings),
        "warnings": warnings,
        "network_output_structurally_consistent": consistent,
        "network_structure": structure,
    }
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    raise SystemExit(0 if report["status"].endswith("PASSED") else 2)
