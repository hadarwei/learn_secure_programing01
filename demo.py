#!/usr/bin/env python3
"""One command to run the whole demo.

  python demo.py all            run every station's exploit on both versions
  python demo.py s2             run one station
  python demo.py s1 --serve vulnerable   leave one server up on :8000
                                         so you can use curl by hand
  python demo.py s1 --ui                 browser demo at :8080 with a
                                         vulnerable/fixed switch
  python demo.py app [--port N]          one "real" web app at :8080 (or
                                         --port N) that covers all four stations

Exit code is non-zero if any station does NOT behave as expected
(vulnerable version exploited, fixed version blocking).
"""
import argparse
import os
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIONS = {
    "s1": ("s1_idor", "Broken access control (IDOR)"),
    "s2": ("s2_sqli", "SQL injection"),
    "s3": ("s3_chatbot", "Chatbot: injection + excessive agency"),
    "s4": ("s4_secrets", "Secrets and verbose errors"),
}
PORTS = {"vulnerable": 8101, "fixed": 8102}
FAKE_ROTATED_KEY = "rotated-key-from-env-not-in-git"  # fake, demo only


def spawn(station, variant, port, db_name=None, keep_db=False):
    folder = STATIONS[station][0]
    pythonpath = os.pathsep.join(
        p for p in (ROOT, os.environ.get("PYTHONPATH")) if p)
    env = dict(os.environ, PYTHONPATH=pythonpath,
               SVCDESK_DB=os.path.join(
                   ROOT, "data", db_name or f"{station}_{variant}.db"),
               LLM_BACKEND="mock")
    if keep_db:
        env["SVCDESK_KEEP_DB"] = "1"
    if variant == "fixed":
        env["SVCDESK_API_KEY"] = FAKE_ROTATED_KEY
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn",
         f"stations.{folder}.{variant}:app",
         "--port", str(port), "--log-level", "warning"],
        cwd=ROOT, env=env)


def wait_ready(proc, label, port):
    for _ in range(150):
        if proc.poll() is not None:
            raise SystemExit(f"{label} failed to start")
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.1)
    proc.terminate()
    raise SystemExit(f"{label} did not open port {port}")


def start(station, variant, port):
    proc = spawn(station, variant, port)
    wait_ready(proc, f"{station}/{variant}", port)
    return proc


def run_exploit(station, port):
    path = os.path.join(ROOT, "stations", STATIONS[station][0],
                        "exploit.py")
    out = subprocess.run([sys.executable, path, f"http://127.0.0.1:{port}"],
                         capture_output=True, text=True)
    return out.returncode == 0, out.stdout + out.stderr


def demo(station):
    print(f"\n=== {station.upper()}: {STATIONS[station][1]} ===")
    results = {}
    for variant, port in PORTS.items():
        proc = start(station, variant, port)
        try:
            worked, output = run_exploit(station, port)
        finally:
            proc.terminate()
            proc.wait()
        results[variant] = worked
        print(f"--- {variant} (port {port}) ---")
        print("".join("  " + line + "\n"
                      for line in output.strip().splitlines()))
    ok = results["vulnerable"] and not results["fixed"]
    print(("PASS" if ok else "FAIL") +
          f": vulnerable exploited={results['vulnerable']}, "
          f"fixed exploited={results['fixed']}")
    return ok


def serve(station, variant):
    proc = start(station, variant, 8000)
    print(f"{station}/{variant} listening on http://127.0.0.1:8000 "
          "(Ctrl+C to stop). Tokens: tok-alice tok-bob tok-carol tok-admin")
    try:
        proc.wait()
    except KeyboardInterrupt:
        proc.terminate()


def run_ui(station, port=8080):
    from ui.server import serve
    procs = []
    try:
        for variant, backend_port in PORTS.items():
            procs.append(start(station, variant, backend_port))
        print(f"{station}: open http://127.0.0.1:{port} in your browser "
              "(Ctrl+C to stop). Server logs appear below.")
        serve(station, PORTS, port)
    except KeyboardInterrupt:
        pass
    finally:
        for proc in procs:
            proc.terminate()


def run_app(port=8080):
    """The unified web app: all four stations behind one 'real' site."""
    from webapp.server import DB_NAMES, backend_ports, seed, serve
    ports = backend_ports()
    seed()
    procs = {}
    try:
        for (station, variant), backend_port in ports.items():
            procs[(station, variant)] = spawn(
                station, variant, backend_port,
                db_name=DB_NAMES[variant], keep_db=True)
        for (station, variant), proc in procs.items():
            wait_ready(proc, f"{station}/{variant}",
                       ports[(station, variant)])
        print(f"App ready: open http://127.0.0.1:{port} "
              "(Ctrl+C to stop). Server logs appear below.")
        serve(ports, port)
    except KeyboardInterrupt:
        pass
    finally:
        for proc in procs.values():
            proc.terminate()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("station", choices=[*STATIONS, "all", "app"])
    parser.add_argument("--serve", choices=PORTS,
                        help="start one version on :8000 for curl")
    parser.add_argument("--port", type=int, default=8080,
                        help="port for app/--ui (default 8080)")
    parser.add_argument("--ui", action="store_true",
                        help="browser demo on :8080 (both versions)")
    args = parser.parse_args()
    if args.station == "app":
        run_app(args.port)
        sys.exit(0)
    if args.ui:
        if args.station == "all":
            parser.error("--ui needs a single station")
        run_ui(args.station, args.port)
        sys.exit(0)
    if args.serve:
        if args.station == "all":
            parser.error("--serve needs a single station")
        serve(args.station, args.serve)
        sys.exit(0)
    chosen = list(STATIONS) if args.station == "all" else [args.station]
    results = [demo(s) for s in chosen]
    sys.exit(0 if all(results) else 1)
