#!/usr/bin/env python3
"""Compact gpu2 environment, Songdo S2A readout, UDOT 10-signal manifest, and TraffiDent ZIP/mirror probe."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time
from urllib.request import Request, urlopen


def check_py_env(py_bin: str) -> dict:
    if not Path(py_bin).exists():
        return {"exists": False}
    code = (
        "import json, sys\n"
        "pkgs = ['numpy','pandas','scipy','pyarrow','sklearn','torch','traci','sumolib','matplotlib']\n"
        "out = {'python': sys.version.split()[0], 'pkgs': {}}\n"
        "for p in pkgs:\n"
        "  try:\n"
        "    m = __import__(p)\n"
        "    out['pkgs'][p] = getattr(m, '__version__', 'installed')\n"
        "  except Exception:\n"
        "    out['pkgs'][p] = None\n"
        "print(json.dumps(out))\n"
    )
    try:
        r = subprocess.run([py_bin, "-c", code], capture_output=True, text=True, timeout=20)
        if r.returncode == 0 and r.stdout.strip():
            d = json.loads(r.stdout.strip().splitlines()[-1])
            d["exists"] = True
            return d
        return {"exists": True, "rc": r.returncode, "stderr": r.stderr[-300:]}
    except Exception as exc:
        return {"exists": True, "error": str(exc)}


def probe_traffident_zip_cd() -> dict:
    """Read tail of Kaggle TraffiDent ZIP via HTTP 206 Range to list exact member names & sizes."""
    url = "https://www.kaggle.com/api/v1/datasets/download/gpxlcj/xtraffic"
    res: dict = {"url": url}
    try:
        req = Request(url, headers={"User-Agent": "Mozilla/5.0", "Range": "bytes=0-15"})
        with urlopen(req, timeout=30) as resp:
            res["head_status"] = resp.status
            res["content_range"] = resp.headers.get("Content-Range")
            res["accept_ranges"] = resp.headers.get("Accept-Ranges")
            cr = res["content_range"] or ""
            total_sz = int(cr.split("/")[-1]) if "/" in cr else None
            res["total_size"] = total_sz
        if total_sz:
            tail_len = min(131072, total_sz)
            start = total_sz - tail_len
            req2 = Request(url, headers={"User-Agent": "Mozilla/5.0", "Range": f"bytes={start}-{total_sz - 1}"})
            with urlopen(req2, timeout=30) as resp2:
                buf = resp2.read()
            res["tail_status"] = resp2.status
            res["tail_bytes"] = len(buf)
            # Parse ZIP64 or ZIP32 EOCD and central directory entries present in tail
            eocd_pos = buf.rfind(b"PK\x05\x06")
            zip64_eocd_pos = buf.rfind(b"PK\x06\x06")
            res["has_eocd"] = eocd_pos >= 0
            res["has_zip64_eocd"] = zip64_eocd_pos >= 0
            # Scan all central directory headers PK\x01\x02 inside tail buffer
            entries = []
            pos = 0
            while True:
                p = buf.find(b"PK\x01\x02", pos)
                if p < 0 or p + 46 > len(buf):
                    break
                _, _, _, _, comp_m, _, _, crc, csz, usz, fn_len, ex_len, cm_len = struct.unpack_from(
                    "<IHHHHHHIIIHHH", buf, p
                )
                fn_start = p + 46
                fn = buf[fn_start : fn_start + fn_len].decode("utf-8", errors="replace")
                # Check ZIP64 extra field if csz or usz == 0xFFFFFFFF
                ex = buf[fn_start + fn_len : fn_start + fn_len + ex_len]
                rel_off = struct.unpack_from("<I", buf, p + 42)[0]
                if csz == 0xFFFFFFFF or usz == 0xFFFFFFFF or rel_off == 0xFFFFFFFF:
                    ep = 0
                    while ep + 4 <= len(ex):
                        eid, esz = struct.unpack_from("<HH", ex, ep)
                        ep += 4
                        if eid == 0x0001:
                            vals = list(struct.unpack_from(f"<{esz // 8}Q", ex, ep))
                            vi = 0
                            if usz == 0xFFFFFFFF and vi < len(vals):
                                usz = vals[vi]; vi += 1
                            if csz == 0xFFFFFFFF and vi < len(vals):
                                csz = vals[vi]; vi += 1
                            if rel_off == 0xFFFFFFFF and vi < len(vals):
                                rel_off = vals[vi]; vi += 1
                            break
                        ep += esz
                entries.append({"name": fn, "comp_mb": round(csz / 1e6, 2), "uncomp_mb": round(usz / 1e6, 2), "off": rel_off})
                pos = fn_start + fn_len + ex_len + cm_len
            res["cd_entries_in_tail"] = len(entries)
            res["entries_preview"] = entries[:40]
            if len(entries) > 40:
                res["entries_tail"] = entries[-15:]
    except Exception as exc:
        res["error"] = f"{type(exc).__name__}: {exc}"

    # Also check XAITraffic/XTraffic GitHub README for alternate fast mirrors (HuggingFace/Zenodo/etc.)
    try:
        req_gh = Request(
            "https://raw.githubusercontent.com/XAITraffic/XTraffic/main/README.md",
            headers={"User-Agent": "NaturePaper_PINN_ST-v3/1.0"},
        )
        with urlopen(req_gh, timeout=20) as rgh:
            txt = rgh.read().decode("utf-8", errors="replace")
        urls = [line.strip() for line in txt.splitlines() if "http" in line or "huggingface" in line.lower() or "zenodo" in line.lower() or "kaggle" in line.lower() or "drive" in line.lower()]
        res["xtraffic_readme_links"] = urls[:20]
    except Exception as exc:
        res["xtraffic_readme_err"] = str(exc)
    return res


def main() -> int:
    root = Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    out: dict = {
        "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "disk_free_gib": round(shutil.disk_usage(root).free / (1024 ** 3), 2) if root.exists() else None,
    }

    # 1. Python envs & SUMO binaries
    out["py_envs"] = {
        "sys_python3": check_py_env("/usr/bin/python3"),
        "pinn_py311": check_py_env("/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python"),
    }
    bins = {}
    for b in ("sumo", "netconvert", "duarouter"):
        p = shutil.which(b)
        if not p:
            for cand in (
                f"/usr/bin/{b}",
                f"/usr/local/bin/{b}",
                f"/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/{b}",
                f"/home/erzhu419/.local/bin/{b}",
            ):
                if Path(cand).exists():
                    p = cand
                    break
        bins[b] = p
    out["sumo_binaries"] = bins
    env_dirs = []
    for base in ("/home/erzhu419/NaturePaper_PINN_ST_envs", "/home/erzhu419/miniconda3/envs"):
        bp = Path(base)
        if bp.exists():
            env_dirs.extend(str(p) for p in sorted(bp.iterdir())[:15])
    out["env_dirs"] = env_dirs

    # 2. Songdo S0 6/6 summary (handles list or dict members)
    s0_sd = root / "summaries" / "s0_songdo_range_summary.json"
    if s0_sd.exists():
        d = json.loads(s0_sd.read_text(encoding="utf-8"))
        m_raw = d.get("members") or []
        m_list = list(m_raw.values()) if isinstance(m_raw, dict) else list(m_raw)
        out["songdo_s0_6of6"] = {
            "overall_status": d.get("overall_status"),
            "completed_members": d.get("completed_members"),
            "elapsed_seconds": d.get("elapsed_seconds"),
            "members": [
                {
                    "member": v.get("member") or v.get("slot"),
                    "status": v.get("status"),
                    "rows": v.get("rows"),
                    "crc32_match": v.get("crc32_match"),
                }
                for v in m_list
            ],
            "simultaneous_overlaps": d.get("simultaneous_overlaps"),
        }

    # 3. Songdo S2A compact summary (geometry + Site A/B/E top 5 congested sections in km/h & m/s!)
    s2_sd = root / "stage_s2_songdo" / "songdo_s2_compact_summary.json"
    if s2_sd.exists():
        d = json.loads(s2_sd.read_text(encoding="utf-8"))
        profiles_compact = {}
        for k, p in (d.get("site_session_profiles") or {}).items():
            secs = p.get("road_sections") or {}
            ranked = []
            for rs, sv in secs.items():
                if (sv.get("rows") or 0) < 500:
                    continue
                p50_kmh = sv.get("speed_p50_mps")
                p90_kmh = sv.get("speed_p90_mps")
                ranked.append({
                    "rs": rs,
                    "rows": sv.get("rows"),
                    "lanes": sv.get("lanes"),
                    "offset_m": sv.get("offset_from_site_center_m"),
                    "span_m": sv.get("spatial_span_m"),
                    "p50_kmh": p50_kmh,
                    "p50_mps": round(p50_kmh / 3.6, 2) if p50_kmh is not None else None,
                    "p90_kmh": p90_kmh,
                    "stop_lt1kmh": sv.get("stopped_frac_lt1mps"),
                })
            ranked.sort(key=lambda x: -(x["stop_lt1kmh"] or 0.0))
            profiles_compact[k] = {
                "rows": p.get("rows"),
                "vis1_frac": p.get("vis1_frac"),
                "centroid_epsg5186": p.get("centroid_epsg5186"),
                "overall_stop_lt1kmh": p.get("overall_stopped_frac_lt1mps"),
                "n_sections": len(secs),
                "top5_congested": ranked[:5],
            }
        out["songdo_s2a"] = {
            "files_analyzed": d.get("files_analyzed"),
            "inter_site_geometry_epsg5186": d.get("inter_site_geometry_epsg5186"),
            "profiles": profiles_compact,
        }

    # 4. UDOT 10-signal downloaded files on disk
    udot_dir = root / "udot_atspm_8229485"
    if udot_dir.exists():
        out["udot_files"] = [
            {"name": str(p.relative_to(udot_dir)), "mb": round(p.stat().st_size / 1e6, 2)}
            for p in sorted(udot_dir.rglob("*"))
            if p.is_file()
        ]

    # 5. Probe TraffiDent ZIP Central Directory via HTTP 206 Range + GitHub README mirrors!
    out["traffident_zip_probe"] = probe_traffident_zip_cd()

    print("===SUMMARY_JSON_START===")
    print(json.dumps(out, indent=2, ensure_ascii=False))
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
