#!/usr/bin/env python3
"""Run an RP1 HUB75 candidate on a totem and capture it with Saleae."""

import argparse
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path


DEFAULT_TARGET = "michael@totem1.local"
DEFAULT_REMOTE_DIR = "/tmp/rp1-hacking/launch_core1"
DEFAULT_CAPTURE_PY = "/tmp/saleae-venv/bin/python"
DEFAULT_CAPTURE_PORT = 10430


def remote_env_map(items):
    env = {}

    for item in items:
        name, sep, value = item.partition("=")

        if not sep or not name:
            continue
        env[name] = value

    return env


def infer_planes(candidate: str) -> int:
    match = re.search(r"(?:^|-)frame(?P<planes>\d+)(?:-|$)", candidate)
    if match:
        return int(match.group("planes"))
    return 11


def run_checked(cmd, **kwargs):
    return subprocess.run(cmd, check=True, text=True, **kwargs)


def captured_channels(channels):
    if not channels:
        return set(range(7))
    return {int(ch.strip()) for ch in channels.split(",") if ch.strip()}


def probe_ready(target: str, remote_dir: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=5",
            target,
            f"test -x {remote_dir}/rp1_core1_launch_mem && echo ready || "
            f"{{ echo missing-rp1_core1_launch_mem; exit 3; }}",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def probe_remote_state32_pattern(target: str, remote_dir: str,
                                 pattern: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=5",
            target,
            "cd "
            + shlex.quote(remote_dir)
            + " && strings rp1_hub75_seed_state32 2>/dev/null | "
              "grep -Fqx "
            + shlex.quote(pattern),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def capture_preflight(capture_python: str, capture_script: Path, outdir: Path,
                      capture_port: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            capture_python,
            str(capture_script),
            str(outdir),
            "--preflight",
            "--port",
            str(capture_port),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate", help="candidate accepted by rp1_hub75_run_candidate.sh")
    parser.add_argument("outdir", help="local output directory")
    parser.add_argument("--target", default=DEFAULT_TARGET)
    parser.add_argument("--remote-dir", default=DEFAULT_REMOTE_DIR)
    parser.add_argument("--run-seconds", type=float, default=5.0)
    parser.add_argument("--capture-seconds", type=float, default=0.005)
    parser.add_argument("--capture-delay", type=float, default=0.5)
    parser.add_argument("--capture-python", default=DEFAULT_CAPTURE_PY)
    parser.add_argument("--capture-port", type=int, default=DEFAULT_CAPTURE_PORT)
    parser.add_argument("--sample-rate", type=int,
                        help="Saleae digital sample rate for capture")
    parser.add_argument("--threshold", type=float,
                        help="Saleae digital threshold voltage")
    parser.add_argument("--channels",
                        help="comma-separated Saleae digital channels to capture")
    parser.add_argument("--rows", type=int, default=32)
    parser.add_argument("--planes", type=int,
                        help="PWM planes for logic FPS inference; defaults from candidate frameN suffix")
    parser.add_argument("--panels", type=int, default=4)
    parser.add_argument("--target-aggregate-fps", type=float, default=1200.0)
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--wait-clean", action="store_true",
                        help="poll until the no-PIO RP1 core1 launcher is present")
    parser.add_argument("--wait-timeout", type=float, default=180.0)
    parser.add_argument("--wait-interval", type=float, default=2.0)
    parser.add_argument(
        "--remote-env",
        action="append",
        default=[],
        help="environment assignment to prefix on the remote runner, e.g. NAME=1",
    )
    args = parser.parse_args()

    repo_dir = Path(__file__).resolve().parent
    capture_script = repo_dir / "rp1_logic_capture.py"
    summary_script = repo_dir / "rp1_hub75_result_summary.py"
    control_script = repo_dir / "rp1_hub75_control_check.py"
    outdir = Path(args.outdir).expanduser().resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    remote_log = outdir / "remote.txt"
    planes = args.planes if args.planes is not None else infer_planes(args.candidate)
    remote_env = remote_env_map(args.remote_env)
    preflight = capture_preflight(args.capture_python, capture_script, outdir,
                                  args.capture_port)
    (outdir / "capture_preflight.txt").write_text(preflight.stdout)
    if preflight.returncode:
        print(preflight.stdout, end="")
        print("capture preflight failed before remote launch", file=sys.stderr)
        return preflight.returncode

    deadline = time.monotonic() + args.wait_timeout
    probe = probe_ready(args.target, args.remote_dir)
    while args.wait_clean and probe.returncode and time.monotonic() < deadline:
        print(probe.stdout, end="")
        print("waiting for no-PIO RP1 launcher...", file=sys.stderr)
        time.sleep(args.wait_interval)
        probe = probe_ready(args.target, args.remote_dir)
    if probe.returncode or "ready" not in probe.stdout:
        print(probe.stdout, end="")
        print("no-PIO RP1 core1 launcher is not available on the target",
              file=sys.stderr)
        return 1
    pattern = remote_env.get("RP1_HUB75_SEED_STATE32_PATTERN")
    if pattern:
        pattern_probe = probe_remote_state32_pattern(args.target,
                                                     args.remote_dir,
                                                     pattern)
        if pattern_probe.returncode:
            print(
                "remote rp1_hub75_seed_state32 does not advertise "
                f"RP1_HUB75_SEED_STATE32_PATTERN={pattern}; "
                "rebuild/sync the remote helper before capturing",
                file=sys.stderr,
            )
            return 1

    env_prefix = " ".join(shlex.quote(item) for item in args.remote_env)
    if env_prefix:
        env_prefix += " "
    remote_cmd = (
        f"cd {args.remote_dir} && "
        f"{env_prefix}./rp1_hub75_run_candidate.sh {args.candidate} {args.run_seconds}"
    )
    with remote_log.open("w") as log:
        proc = subprocess.Popen(
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ConnectTimeout=5",
                args.target,
                remote_cmd,
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
        )

        time.sleep(args.capture_delay)
        if proc.poll() is not None:
            print(remote_log.read_text(errors="replace"), end="")
            print(f"remote runner exited before capture: rc={proc.returncode}", file=sys.stderr)
            return proc.returncode or 1

        capture_cmd = [
            args.capture_python,
            str(capture_script),
            str(outdir),
            "--seconds",
            str(args.capture_seconds),
            "--rows",
            str(args.rows),
            "--planes",
            str(planes),
            "--panels",
            str(args.panels),
            "--target-aggregate-fps",
            str(args.target_aggregate_fps),
        ]
        if args.no_save:
            capture_cmd.append("--no-save")
        if args.sample_rate:
            capture_cmd.extend(["--sample-rate", str(args.sample_rate)])
        if args.threshold is not None:
            capture_cmd.extend(["--threshold", str(args.threshold)])
        if args.channels:
            capture_cmd.extend(["--channels", args.channels])
        capture_cmd.extend(["--port", str(args.capture_port)])
        capture = subprocess.run(capture_cmd, text=True)
        rc = proc.wait()

    print(remote_log.read_text(errors="replace"), end="")
    if capture.returncode:
        print(f"capture failed: rc={capture.returncode}", file=sys.stderr)
        return capture.returncode
    if rc:
        print(f"remote runner failed: rc={rc}", file=sys.stderr)
        return rc
    digital_csv = outdir / "digital.csv"
    if digital_csv.exists() and control_script.exists() and captured_channels(args.channels) >= set(range(7)):
        control = subprocess.run(
            [sys.executable, str(control_script), str(digital_csv)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        control_text = control.stdout
        (outdir / "control.txt").write_text(control_text)
        print(control_text, end="")
        if control.returncode:
            print(f"control check reported violations: rc={control.returncode}",
                  file=sys.stderr)
    subprocess.run([sys.executable, str(summary_script), str(outdir)], text=True)
    print(f"measurement_dir={outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
