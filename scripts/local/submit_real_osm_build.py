import base64, pathlib, subprocess, zlib

root = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
slc_b64 = base64.b64encode(zlib.compress((root / "artifacts/local_data/real_osm_v4/slc_700e_merged_real.osm").read_bytes(), 9)).decode()
par_b64 = base64.b64encode(zlib.compress((root / "artifacts/local_data/real_osm_v4/paris_bsg_arterial_real.osm").read_bytes(), 9)).decode()
py_b64 = base64.b64encode(zlib.compress((root / "scripts/remote/v3_s3_s4/run_v4_build_real_osm_nets.py").read_bytes(), 9)).decode()
py = "/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python"
out = "/home/erzhu419/NaturePaper_PINN_ST_runs/v4_flagship/real_osm_nets"
sdir = "/home/erzhu419/NaturePaper_PINN_ST_runs/v4_flagship/scripts"

cmd = (
    f"mkdir -p {out} {sdir} && "
    f"{py} -c \"import base64,pathlib,zlib; pathlib.Path('{out}/slc_700e_merged_real.osm').write_bytes(zlib.decompress(base64.b64decode('{slc_b64}')))\" && "
    f"{py} -c \"import base64,pathlib,zlib; pathlib.Path('{out}/paris_bsg_arterial_real.osm').write_bytes(zlib.decompress(base64.b64decode('{par_b64}')))\" && "
    f"{py} -c \"import base64,pathlib,zlib; pathlib.Path('{sdir}/run_v4_build_real_osm_nets.py').write_bytes(zlib.decompress(base64.b64decode('{py_b64}')))\" && "
    f"{py} -B {sdir}/run_v4_build_real_osm_nets.py"
)

res = subprocess.run([
    r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd", "submit",
    "--description", "v4_build_real_osm_nets",
    "--cmd", cmd,
    "--cwd", "/home/erzhu419/NaturePaper_PINN_ST_runs",
    "--signature", "v4_build_real_osm_nets",
    "--require-node", "gpu2",
    "--vram", "0", "--cpu", "1", "--ram-mb", "4096", "--max-auto-retry", "0",
    "--allow-cpu-training",
    "--cpu-training-justification", "Compile real OpenStreetMap SLC 700E and Paris Bd St-Germain into SUMO .net.xml via netconvert (~10s CPU)"
], capture_output=True, text=True)
print("SUBMIT RC:", res.returncode)
print(res.stdout)
print(res.stderr)
