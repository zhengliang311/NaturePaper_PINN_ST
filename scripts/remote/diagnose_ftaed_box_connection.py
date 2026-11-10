"""One GPU2 Box connection diagnosis: DNS and <=3 HEADs, never GET/body read.

Uses urllib's existing proxy route and default certificate verification.
45 s, 512 MiB, CPU23, no retry and no network/environment configuration edits.
"""
import argparse
from datetime import datetime, timezone
import http.client
import json
import os
from pathlib import Path
import platform
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

URL = ("https://vanderbilt.box.com/index.php?rm=box_download_shared_file"
       "&shared_name=f2hs7pvrivdzgzklui31uvutwggbuttz&file_id=f_1622801619738")


def endpoint(url):
    parsed = urllib.parse.urlsplit(url if "://" in url else "http://" + url)
    return {"scheme": parsed.scheme, "host": parsed.hostname, "port": parsed.port,
            "credentials_present": parsed.username is not None}


def error_detail(exc):
    reason = getattr(exc, "reason", exc)
    # Network errors need their actual reason; omit signed URLs if present.
    message = str(reason)
    if "://" in message:
        message = "URL-bearing exception text omitted; type/errno retained"
    return {"type": type(exc).__name__, "reason_type": type(reason).__name__,
            "reason": message[:500], "errno": getattr(reason, "errno", None),
            "ssl_verify_code": getattr(reason, "verify_code", None)}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def diagnose(report):
    proxies = urllib.request.getproxies()
    report["proxies"] = {k: endpoint(v) for k, v in proxies.items() if k != "no"}
    report["no_proxy_present"] = bool(proxies.get("no"))
    report["ca_environment_present"] = {
        k: bool(os.environ.get(k)) for k in ("SSL_CERT_FILE", "SSL_CERT_DIR")}
    report["ca_defaults"] = ssl.get_default_verify_paths()._asdict()
    context = ssl.create_default_context()
    report["certificate_verification"] = {
        "check_hostname": context.check_hostname, "verify_mode": int(context.verify_mode)}
    current = URL
    report["hops"] = []
    for index in range(3):
        host = urllib.parse.urlsplit(current).hostname
        bypass = urllib.request.proxy_bypass(host)
        selected_proxy = proxies.get("https") if not bypass else None
        dns_host = endpoint(selected_proxy)["host"] if selected_proxy else host
        hop = {"index": index, "endpoint": endpoint(current), "method": "HEAD",
               "proxy_bypassed": bypass, "dns_host": dns_host,
               "route": "configured_https_proxy" if selected_proxy else "direct",
               "phase": "dns", "started_monotonic": time.monotonic()}
        report["hops"].append(hop)
        resolved = socket.getaddrinfo(dns_host, 443, type=socket.SOCK_STREAM)
        hop["dns_addresses"] = sorted({item[4][0] for item in resolved})

        class Connection(http.client.HTTPSConnection):
            def connect(self):
                hop["phase"] = "tcp_proxy_tunnel_or_tls"
                super().connect()
                hop["tls"] = {"version": self.sock.version(),
                              "cipher": self.sock.cipher(),
                              "peer": list(self.sock.getpeername())}
                hop["phase"] = "http_headers"

        class Handler(urllib.request.HTTPSHandler):
            def https_open(self, req):
                return self.do_open(Connection, req, context=context)

        opener = urllib.request.build_opener(Handler(), NoRedirect())
        request = urllib.request.Request(
            current, method="HEAD", headers={"User-Agent": "NaturePaper-metadata/1"})
        hop["phase"] = "request_open"
        try:
            response = opener.open(request, timeout=8)
        except urllib.error.HTTPError as exc:
            response = exc  # Including redirects; headers only, never read().
        try:
            hop["http_status"] = response.code
            hop["content_length"] = response.headers.get("Content-Length")
            hop["content_type"] = response.headers.get("Content-Type")
            location = response.headers.get("Location")
        finally:
            response.close()
        hop["phase"] = "headers_received"
        hop["elapsed_seconds"] = time.monotonic() - hop.pop("started_monotonic")
        if hop["http_status"] not in (301, 302, 303, 307, 308) or not location:
            report["status"] = "HEAD_RESPONSE_OBSERVED"
            return
        current = urllib.parse.urljoin(current, location)
        hop["redirect_endpoint"] = endpoint(current)
        if urllib.parse.urlsplit(current).scheme != "https":
            report["status"] = "STOP_NON_HTTPS_REDIRECT"
            return
    report["status"] = "STOP_HEAD_HOP_LIMIT"


def main():
    import resource
    import signal
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
    resource.setrlimit(resource.RLIMIT_CPU, (15, 15))
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    report = {"source_commit": args.source_commit, "previous_task": "t30914",
              "started_utc": datetime.now(timezone.utc).isoformat(),
              "host": platform.node(), "python": platform.python_version(),
              "executable": sys.executable, "cpu_affinity_before": sorted(os.sched_getaffinity(0)),
              "max_seconds": 45, "max_memory_MiB": 512, "max_HEAD_requests": 3,
              "automatic_retries": 0, "response_body_read": False,
              "network_configuration_modified": False,
              "physical_runtime_profile": "NA: connection diagnosis, no data/physics"}

    def expired(*_):
        raise TimeoutError("Fixed 45 s diagnosis budget exhausted")

    signal.signal(signal.SIGALRM, expired)
    signal.alarm(45)
    code = 1
    try:
        if report["cpu_affinity_before"] != [23] or sys.version_info[:2] != (3, 11):
            raise RuntimeError("Expected Python 3.11 and CPU23 before network access")
        diagnose(report)
        code = 0
    except Exception as exc:
        report["status"] = "CONNECTION_FAILURE_OBSERVED"
        report["error"] = error_detail(exc)
    finally:
        signal.alarm(0)
        if report.get("hops") and "started_monotonic" in report["hops"][-1]:
            hop = report["hops"][-1]
            hop["elapsed_seconds"] = time.monotonic() - hop.pop("started_monotonic")
        report.update(exit_code=code, ended_utc=datetime.now(timezone.utc).isoformat(),
                      elapsed_seconds=time.monotonic() - started,
                      cpu_affinity_after=sorted(os.sched_getaffinity(0)),
                      peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        output = json.dumps(report, ensure_ascii=False, sort_keys=True)
        with (args.output_dir / "connection-summary.json").open("x", encoding="utf-8") as stream:
            stream.write(output + "\n")
        print(output, flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
