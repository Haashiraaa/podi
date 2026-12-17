"""Check that a running API works end to end: health, sign-up or login, setups, plug-ins.

Start the API first (python -m backend.src.main), then:

    python -m scripts.test.api                                    # signs up a throwaway account
    python -m scripts.test.api --email me@example.com --password ...   # uses your account
    python -m scripts.test.api --url http://my-server:8000

The throwaway account stays in the database (there is no account deletion yet). The setup
the check makes is disabled, so the scheduler never runs it, and it is deleted at the end.
"""

from __future__ import annotations

import argparse
import secrets
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import requests

PASSWORD = "check-" + "x" * 12


class Response(Protocol):
    status_code: int

    def json(self) -> Any: ...  # noqa: ANN401


Send = Callable[..., Response]  # requests.Session.request, or a test client's request


@dataclass
class Api:
    """Sends requests to base_url + path with the login token, and records each check."""

    send: Send
    base_url: str = ""
    token: str = ""
    failures: list[str] = field(default_factory=list)

    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Response:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        return self.send(method, self.base_url + path, json=body, headers=headers)

    def check(self, name: str, response: Response, expected: int) -> Any:  # noqa: ANN401
        ok = response.status_code == expected
        print(f"{'ok  ' if ok else 'FAIL'} {name} ({response.status_code})")
        if not ok:
            self.failures.append(name)
        return response.json() if ok and response.status_code != 204 else None


def sign_in(api: Api, email: str | None, password: str | None) -> None:
    if email and password:
        found = api.check("log in", api.call("POST", "/api/auth/login", {"email": email, "password": password}), 200)
    else:
        throwaway = {"email": f"podi-check-{secrets.token_hex(4)}@example.com", "password": PASSWORD}
        found = api.check("sign up a throwaway account", api.call("POST", "/api/auth/register", throwaway), 201)
    api.token = found["access_token"] if found else ""


def check_setups(api: Api) -> None:
    body = {"name": f"api-check-{secrets.token_hex(3)}", "enabled": False,
            "config": {"notifier": {"name": "console"}}}
    made = api.check("create a setup", api.call("POST", "/api/setups", body), 201)
    if not made:
        return
    path = f"/api/setups/{made['id']}"
    api.check("list setups", api.call("GET", "/api/setups"), 200)
    api.check("rename the setup", api.call("PATCH", path, {"name": body["name"] + "-x"}), 200)
    api.check("list its signals", api.call("GET", path + "/signals"), 200)
    api.check("delete the setup", api.call("DELETE", path), 204)


STEPS: list[Callable[[Api], object]] = [
    lambda api: api.check("who am I", api.call("GET", "/api/auth/me"), 200),
    lambda api: api.check("list plug-ins", api.call("GET", "/api/plugins"), 200),
    check_setups,
    lambda api: api.check("log out", api.call("POST", "/api/auth/logout"), 204),
]


def run(api: Api, email: str | None = None, password: str | None = None) -> int:
    api.check("health", api.call("GET", "/api/health"), 200)
    sign_in(api, email, password)
    if api.token:
        for step in STEPS:
            step(api)
    print("all checks passed" if not api.failures else f"{len(api.failures)} failed: {', '.join(api.failures)}")
    return 1 if api.failures or not api.token else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="where the API runs")
    parser.add_argument("--email", help="sign in with this account instead of a throwaway one")
    parser.add_argument("--password")
    args = parser.parse_args(argv)
    try:
        return run(Api(requests.Session().request, args.url.rstrip("/")), args.email, args.password)
    except requests.ConnectionError:
        sys.exit(f"Nothing answers at {args.url}. Start the API first: python -m backend.src.main")


if __name__ == "__main__":
    raise SystemExit(main())
