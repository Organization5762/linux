#!/usr/bin/env python3
"""Run repeated RP1 HUB75 measurements and apply stability checks."""

import argparse
import subprocess
import sys
from pathlib import Path


DEFAULT_TARGET = "michael@totem1.local"
DEFAULT_REMOTE_DIR = "/tmp/rp1-hacking/launch_core1"


def run(cmd: list[str], *, log=None) -> int:
    print(" ".join(cmd), flush=True)
    return subprocess.run(cmd, text=True, stdout=log or None, stderr=subprocess.STDOUT if log else None).returncode


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate")
    parser.add_argument("outroot")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--target", default=DEFAULT_TARGET)
    parser.add_argument("--remote-dir", default=DEFAULT_REMOTE_DIR)
    parser.add_argument("--run-seconds", type=float, default=2.0)
    parser.add_argument("--capture-seconds", type=float, default=0.004)
    parser.add_argument("--capture-delay", type=float, default=0.35)
    parser.add_argument("--sample-rate", type=int, default=250_000_000)
    parser.add_argument("--threshold", type=float,
                        help="Saleae digital threshold voltage")
    parser.add_argument("--channels", default="0,1,2,3,4,5,6")
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--control-skip-boundary", type=int, default=8)
    parser.add_argument("--continue-on-fail", action="store_true")
    parser.add_argument(
        "--remote-env",
        action="append",
        default=[],
        help="environment assignment to pass to the remote runner",
    )
    parser.add_argument(
        "--check-arg",
        action="append",
        default=[],
        help="extra argument passed through to rp1_hub75_stability_check.py",
    )
    parser.add_argument(
        "--lint-arg",
        action="append",
        default=[],
        help="extra argument passed through to rp1_hub75_artifact_lint.py",
    )
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    measure_script = script_dir / "rp1_hub75_measure_candidate.py"
    control_script = script_dir / "rp1_hub75_control_stream_check.py"
    lint_script = script_dir / "rp1_hub75_artifact_lint.py"
    check_script = script_dir / "rp1_hub75_stability_check.py"
    outroot = Path(args.outroot).expanduser().resolve()
    outroot.mkdir(parents=True, exist_ok=True)

    failures = 0
    for index in range(1, args.repeat + 1):
        outdir = outroot / f"run-{index:02d}"
        cmd = [
            sys.executable,
            str(measure_script),
            args.candidate,
            str(outdir),
            "--target",
            args.target,
            "--remote-dir",
            args.remote_dir,
            "--run-seconds",
            str(args.run_seconds),
            "--capture-seconds",
            str(args.capture_seconds),
            "--capture-delay",
            str(args.capture_delay),
            "--sample-rate",
            str(args.sample_rate),
            "--channels",
            args.channels,
            "--wait-clean",
        ]
        if args.threshold is not None:
            cmd.extend(["--threshold", str(args.threshold)])
        if args.no_save:
            cmd.append("--no-save")
        for item in args.remote_env:
            cmd.extend(["--remote-env", item])

        print(f"stability_run={index}/{args.repeat} candidate={args.candidate}", flush=True)
        rc = run(cmd)
        if rc:
            failures += 1
            print(f"measurement_failed run={index} rc={rc}", file=sys.stderr)
            if not args.continue_on_fail:
                return rc
            continue

        control_path = outdir / "control.txt"
        with control_path.open("w") as log:
            rc = run(
                [
                    sys.executable,
                    str(control_script),
                    str(outdir / "digital.csv"),
                    "--skip-boundary",
                    str(args.control_skip_boundary),
                ],
                log=log,
            )
        print(control_path.read_text(), end="")
        if rc:
            failures += 1
            print(f"control_check_failed run={index} rc={rc}", file=sys.stderr)
            if not args.continue_on_fail:
                return rc

        lint_cmd = [
            sys.executable,
            str(lint_script),
            str(outdir),
            "--require-channels-txt",
        ]
        lint_cmd.extend(args.lint_arg)
        rc = run(lint_cmd)
        if rc:
            failures += 1
            print(f"artifact_lint_failed run={index} rc={rc}", file=sys.stderr)
            if not args.continue_on_fail:
                return rc

    check_cmd = [sys.executable, str(check_script), str(outroot)]
    check_cmd.extend(args.check_arg)
    rc = run(check_cmd)
    if rc:
        failures += 1

    print(f"stability_run_done repeat={args.repeat} failures={failures} outroot={outroot}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
