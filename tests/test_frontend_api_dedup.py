from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import textwrap

API_TS_PATH = Path(__file__).resolve().parent.parent / "frontend" / "src" / "lib" / "api.ts"


def _token_fingerprint_py(token: str) -> str:
    mask = 0xFFFFFFFF

    def imul32(a: int, b: int) -> int:
        return ((a & mask) * (b & mask)) & mask

    h1 = 0x811C9DC5
    h2 = (0x01000193 ^ len(token)) & mask
    for i, ch in enumerate(token):
        code = ord(ch)
        h1 ^= code
        h1 = imul32(h1, 0x01000193)
        h2 ^= (code + (i + 1) * 31) & mask
        h2 = imul32(h2, 0x85EBCA6B)
        h2 ^= (h2 >> 13) & mask
    return f"t{len(token)}_{h1:08x}{h2:08x}"


def _build_key_py(
    url: str,
    *,
    method: str = "GET",
    base_url: str = "/api-primary",
    params: dict | None = None,
    headers: dict | None = None,
    stored_token: str | None = None,
) -> str:
    effective_auth = None
    non_auth_headers: dict[str, str] = {}
    if headers:
        for k, v in headers.items():
            if k.lower() == "authorization" and isinstance(v, str) and v.strip():
                effective_auth = v.strip()
            elif k.lower() != "authorization" and v is not None:
                non_auth_headers[k.lower()] = str(v)
    if effective_auth is None and stored_token and stored_token.strip():
        effective_auth = f"Bearer {stored_token.strip()}"
    auth_tag = f"auth:{_token_fingerprint_py(effective_auth)}" if effective_auth else "anon"
    params_key = "" if params is None else json.dumps(params, sort_keys=True, separators=(",", ":"))
    headers_key = "" if not headers else json.dumps(non_auth_headers, sort_keys=True, separators=(",", ":"))
    return f"{method.upper()}|{base_url}|{url}|{params_key}|{headers_key}|{auth_tag}"


def test_api_ts_removes_shared_auth_tag_and_uses_fingerprint() -> None:
    source = API_TS_PATH.read_text(encoding="utf-8")
    assert 'getToken() ? "auth" : "anon"' not in source
    assert "function tokenFingerprint(" in source
    assert "export function buildGetDedupKey(" in source
    assert "inFlightGets.get(key) === promise" in source
    assert "const authTag = authToken ? `auth:${tokenFingerprint(authToken)}` : \"anon\";" in source
    assert "${method}|${baseURL}|${url}|${paramsKey}|${headersKey}|${authTag}" in source


def test_dedup_key_isolates_accounts_rotation_logout_and_request_config() -> None:
    token_a = "eyJhbGciOiJIUzI1NiJ9.account-a-secret-token.sigA"
    token_b = "eyJhbGciOiJIUzI1NiJ9.account-b-secret-token.sigB"
    token_a_rotated = "eyJhbGciOiJIUzI1NiJ9.account-a-rotated-token.sigA2"

    key_a = _build_key_py("/api/bot/status", params={"b": 2, "a": 1}, stored_token=token_a)
    key_a_same = _build_key_py("/api/bot/status", params={"a": 1, "b": 2}, stored_token=token_a)
    key_b = _build_key_py("/api/bot/status", params={"a": 1, "b": 2}, stored_token=token_b)
    key_rotated = _build_key_py("/api/bot/status", params={"a": 1, "b": 2}, stored_token=token_a_rotated)
    key_anon = _build_key_py("/api/bot/status", params={"a": 1, "b": 2}, stored_token=None)
    key_header_override = _build_key_py(
        "/api/bot/status",
        params={"a": 1, "b": 2},
        stored_token=token_a,
        headers={"Authorization": f"Bearer {token_b}"},
    )
    key_diff_base = _build_key_py(
        "/api/bot/status",
        params={"a": 1, "b": 2},
        stored_token=token_a,
        base_url="/api-secondary",
    )
    key_diff_header = _build_key_py(
        "/api/bot/status",
        params={"a": 1, "b": 2},
        stored_token=token_a,
        headers={"X-Client-View": "compact"},
    )

    assert key_a == key_a_same
    assert key_a != key_b
    assert key_a != key_rotated
    assert key_a != key_anon
    assert key_b != key_anon
    assert key_header_override != key_a
    assert key_diff_base != key_a
    assert key_diff_header != key_a

    for raw in (token_a, token_b, token_a_rotated):
        for key in (key_a, key_b, key_rotated, key_anon, key_header_override):
            assert raw not in key


def test_token_fingerprint_matches_js_implementation_when_node_available() -> None:
    node = shutil.which("node")
    if not node:
        return

    token_a = "eyJhbGciOiJIUzI1NiJ9.account-a-secret-token.sigA"
    token_b = "eyJhbGciOiJIUzI1NiJ9.account-b-secret-token.sigB"
    script = textwrap.dedent(
        f"""
        function tokenFingerprint(token) {{
          let h1 = 0x811c9dc5;
          let h2 = 0x01000193 ^ token.length;
          for (let i = 0; i < token.length; i++) {{
            const ch = token.charCodeAt(i);
            h1 ^= ch;
            h1 = Math.imul(h1, 0x01000193);
            h2 ^= ch + (i + 1) * 31;
            h2 = Math.imul(h2, 0x85ebca6b);
            h2 ^= h2 >>> 13;
          }}
          return `t${{token.length}}_${{(h1 >>> 0).toString(16).padStart(8, "0")}}${{(h2 >>> 0).toString(16).padStart(8, "0")}}`;
        }}
        console.log(JSON.stringify([
          tokenFingerprint({json.dumps(f"Bearer {token_a}")}),
          tokenFingerprint({json.dumps(f"Bearer {token_b}")}),
        ]));
        """
    )
    proc = subprocess.run([node, "-e", script], check=True, capture_output=True, text=True)
    fp_a_js, fp_b_js = json.loads(proc.stdout.strip())
    assert fp_a_js == _token_fingerprint_py(f"Bearer {token_a}")
    assert fp_b_js == _token_fingerprint_py(f"Bearer {token_b}")
    assert fp_a_js != fp_b_js
    assert token_a not in fp_a_js
    assert token_b not in fp_b_js
