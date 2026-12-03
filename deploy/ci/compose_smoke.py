"""Runtime smoke test for deploy/compose.yml, run in CI against the built image.

Starts both Compose services on loopback, then checks that the app answers on
its port, that a failed contact send is written to the shared counter volume,
and that the metrics service reads that count back. Exits non-zero on any
failure, after dumping the container logs.

Ports are rebound to 127.0.0.1 through an override file, because the shipped
file binds the app host's private address, which a CI runner does not have.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Final

COMPOSE_FILE: Final = Path("deploy/compose.yml")
APP_URL: Final = "http://127.0.0.1:8080"
METRICS_URL: Final = "http://127.0.0.1:9092/metrics"
COUNTER_LINE: Final = "branchleft_website_contact_form_send_failures_total 1"
READY_TIMEOUT_S: Final = 120.0

OVERRIDE: Final = """\
services:
  website:
    ports: !override
      - '127.0.0.1:8080:8080'
  website-metrics:
    ports: !override
      - '127.0.0.1:9092:9092'
"""


def run_compose(override: Path, *args: str) -> int:
    """Run docker compose with the shipped file plus the loopback override."""
    cmd = [
        "docker",
        "compose",
        "-f",
        str(COMPOSE_FILE),
        "-f",
        str(override),
        *args,
    ]
    print("+ " + " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=False).returncode


def wait_for_app(deadline: float) -> None:
    """Poll the app until it answers 200 on /contact or the deadline passes."""
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{APP_URL}/contact", timeout=5) as resp:
                if resp.status == 200:
                    print("app answered 200 on /contact", flush=True)
                    return
        except (urllib.error.URLError, OSError) as error:
            print(f"app not ready yet: {error}", flush=True)
        time.sleep(2)
    raise RuntimeError(f"app did not answer on {APP_URL}/contact in time")


def post_failing_contact_form() -> None:
    """Submit one valid form whose send must fail (SMTP points at a closed port).

    renderedAt is set well in the past so the minimum-delay bot check passes.
    """
    rendered_at = str(int(time.time() * 1000) - 60_000)
    body = urllib.parse.urlencode(
        {
            "category": "general",
            "email": "smoke@example.com",
            "message": "Compose smoke test: this submission is expected to fail to send.",
            "company": "",
            "renderedAt": rendered_at,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{APP_URL}/contact",
        data=body,
        method="POST",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(request, timeout=30) as resp:
        if resp.status != 200:
            raise RuntimeError(f"contact POST returned {resp.status}")
    print("contact POST answered 200", flush=True)


def check_counter(deadline: float) -> None:
    """Read the metrics endpoint until the failure counter shows 1."""
    last = ""
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(METRICS_URL, timeout=5) as resp:
                last = resp.read().decode("utf-8")
            if COUNTER_LINE in last.splitlines():
                print("metrics service reports the failure counter at 1", flush=True)
                return
        except (urllib.error.URLError, OSError) as error:
            last = str(error)
        time.sleep(2)
    raise RuntimeError(f"counter not 1 on {METRICS_URL}; last response: {last}")


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        override = Path(tmp) / "ci-override.yml"
        override.write_text(OVERRIDE, encoding="utf-8")
        deadline = time.monotonic() + READY_TIMEOUT_S
        status = 1
        try:
            run_compose(override, "config")
            up = run_compose(override, "up", "-d", "--wait", "--wait-timeout", "180")
            if up != 0:
                raise RuntimeError(f"docker compose up exited {up}")
            wait_for_app(deadline)
            post_failing_contact_form()
            check_counter(time.monotonic() + 60)
            status = 0
            print("compose smoke: PASS", flush=True)
        except Exception as error:  # noqa: BLE001 - report every failure, then fail CI
            print(f"compose smoke: FAIL: {error}", file=sys.stderr, flush=True)
        finally:
            run_compose(override, "ps", "-a")
            run_compose(override, "logs", "--no-color")
            run_compose(override, "down", "-v")
        return status


if __name__ == "__main__":
    sys.exit(main())
