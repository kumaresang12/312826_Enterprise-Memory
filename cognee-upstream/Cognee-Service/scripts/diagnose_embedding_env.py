"""Cross-platform diagnostic for the Cognee embedding stack.

What problem this solves
========================

The Bedrock-Cohere embedding pipeline fails for some operators with::

    BedrockException: Malformed input request: #/embedding_types:
    expected type: JSONArray, found: String

while working perfectly for others on the **same** Cognee codebase and
the **same** LiteLLM proxy. Whenever that happens the difference is in
the runtime *environment* (not the code): a different ``litellm``
version, a different ``.env`` value, or a different launcher that fails
to apply the dimensions-strip monkey-patch and therefore forwards a
``dimensions=`` kwarg to the proxy. That kwarg makes the proxy take a
different Bedrock-translation branch, and THAT branch ships the buggy
``embedding_types: "float"`` (string instead of array) to Bedrock.

This script captures the runtime state on one machine in a
deterministic, diff-friendly format so you can run it on two machines
and compare the outputs side by side to pin the divergence in one
round.

How to run
==========

On EACH machine you want to compare:

  1. Activate the cognee venv so this script's interpreter has the same
     ``litellm`` and ``cognee`` packages the live server is using::

        # Windows PowerShell
        & 'C:\\Projects\\Reinv.AI\\cognee\\.venv\\Scripts\\Activate.ps1'

        # macOS / Linux
        source /path/to/cognee/.venv/bin/activate

  2. Run the diagnostic with that venv's Python (``python`` from the
     active venv is fine; you can also pass an absolute interpreter
     path)::

        python "C:\\Projects\\Reinv.AI\\Branch\\May22\\IH\\Cognee-Service\\scripts\\diagnose_embedding_env.py"
        # or on macOS / Linux:
        python /path/to/IH/Cognee-Service/scripts/diagnose_embedding_env.py

  3. Save / paste the output. Repeat on the other machine. ``diff`` the
     two outputs — every line that differs is a candidate cause.

Sections emitted
================

Each section is prefixed with ``[TAG]`` for easy grep / diff::

    [HOST]      OS, hostname, Python interpreter and version
    [VERSIONS]  litellm / cognee / asyncpg / dotenv versions installed
                in the active venv
    [PROCESS]   Currently running Cognee/uvicorn processes with full
                command lines, so you can see whether the launcher is
                ``run_upstream_cognee.py`` (patched) or bare
                ``cognee`` / ``uvicorn`` (unpatched)
    [ENVFILE]   Embedding-related entries from ``Cognee-Service/.env``,
                with secrets redacted to a short sha256 prefix so you
                can still confirm "same secret" between machines
                without leaking the value
    [ENVVARS]   The same scrub, but applied to the LIVE
                ``os.environ`` of this script's interpreter (catches
                vars injected by activation scripts that aren't in
                ``.env``)
    [PATCH]     Whether the dimensions-strip / truncate patches are
                present on the in-process ``litellm.aembedding`` — only
                meaningful when run from INSIDE the live upstream
                process (uncommon)
    [SUMMARY]   One-line guidance for what to look at in the diff

Cross-platform notes
====================

* macOS / Linux process scan: ``ps -eo pid,command`` — universal.
* Windows process scan: tries ``wmic`` first (CSV output is trivial to
  parse) and falls back to PowerShell's ``Get-CimInstance Win32_Process``
  on Windows 11 builds where WMIC has been removed.

Secrets handling
================

Any env value whose KEY matches ``API_KEY`` / ``PASSWORD`` / ``SECRET``
/ ``TOKEN`` / ``CREDENTIAL`` is replaced with
``<set, sha256:XXXXXXXX>``. Matching prefixes across two machines prove
the secret is the SAME without revealing it. Empty values are reported
as ``<unset>`` so you can tell "absent" from "present-but-redacted".
"""

from __future__ import annotations

import hashlib
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

# Keys whose VALUES must be redacted in any output. We match on the key
# name so we redact ``LLM_API_KEY`` and ``POSTGRES_PASSWORD`` equally.
_REDACT_KEY_PATTERN = re.compile(
    r"(API_KEY|PASSWORD|SECRET|TOKEN|CREDENTIAL)",
    re.IGNORECASE,
)

# Keys we consider "embedding/LLM-related" for the .env and live-env
# scans. We deliberately cast a wide net: anything that even MIGHT
# affect which payload the LiteLLM client sends to the proxy belongs
# in this list.
_EMBED_KEY_PATTERN = re.compile(
    r"(EMBEDDING|LLM_ENDPOINT|LLM_MODEL|LLM_API_KEY|LLM_PROVIDER|"
    r"LLM_API_VERSION|LITELLM|AWS_|OPENAI_|BEDROCK_|COHERE_|"
    r"DROP_PARAMS|MOCK_EMBEDDING)",
    re.IGNORECASE,
)


def _header(tag: str) -> None:
    """Print a divider line so sections are easy to grep / diff."""
    pad = max(0, 78 - len(tag) - 3)
    print()
    print(f"[{tag}] " + "-" * pad)


def _redact(key: str, value: str) -> str:
    """Return ``value`` as-is, or a short hash if the key is sensitive.

    Empty values are reported as ``<unset>`` so the diff can tell
    ``"key present, value empty"`` apart from ``"key absent"``.
    """
    if value == "":
        return "<unset>"
    if _REDACT_KEY_PATTERN.search(key):
        digest = hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()
        return f"<set, sha256:{digest[:12]}>"
    return value


# ── Sections ──────────────────────────────────────────────────────────


def section_host() -> None:
    _header("HOST")
    print(f"  os         : {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"  hostname   : {socket.gethostname()}")
    print(f"  python     : {sys.version.split()[0]}")
    print(f"  executable : {sys.executable}")
    print(f"  cwd        : {Path.cwd()}")


def section_versions() -> None:
    """Print versions of every package whose drift can change request payloads."""
    _header("VERSIONS")
    for mod_name in ("litellm", "cognee", "asyncpg", "dotenv", "httpx", "openai"):
        try:
            mod = __import__(mod_name)
            ver = getattr(mod, "__version__", "(no __version__ attr)")
            origin = getattr(mod, "__file__", "(unknown path)")
            print(f"  {mod_name:<10}: {ver}")
            print(f"  {'':10}    @ {origin}")
        except Exception as exc:  # noqa: BLE001
            # Importing a package can raise more than ImportError — e.g.
            # litellm can raise on import if its env-var-driven init
            # hits a broken value. We want to surface that, not crash.
            print(f"  {mod_name:<10}: NOT IMPORTABLE ({exc.__class__.__name__}: {exc})")


def section_process() -> None:
    """Enumerate running processes, highlight cognee/uvicorn launchers.

    The critical diff between machines is whether the upstream was
    launched via ``run_upstream_cognee.py`` (patched) or bare
    ``cognee``/``uvicorn`` (unpatched). The command line tells you
    instantly.
    """
    _header("PROCESS")
    sysname = platform.system()
    try:
        rows = _process_windows() if sysname == "Windows" else _process_posix()
    except Exception as exc:  # noqa: BLE001
        print(f"  failed to enumerate processes: {exc.__class__.__name__}: {exc}")
        return

    pattern = re.compile(
        r"run_upstream_cognee|cognee\.api|uvicorn.*cognee|app\.main|"
        r"Cognee-Service|Cognee-CodeGraph",
        re.IGNORECASE,
    )
    matches = [r for r in rows if pattern.search(r[1])]
    if not matches:
        print("  no running cognee / uvicorn / CodeGraph processes detected")
        return

    for pid, cmd in matches:
        print(f"  pid={pid}")
        # Truncate at 400 chars — paths can get very long on Windows
        # with quoted .venv interpreters, but the launcher signature
        # we care about is always near the front.
        print(f"    cmd = {cmd[:400]}")
        if "run_upstream_cognee" in cmd:
            print(
                "    >>> launcher: run_upstream_cognee.py "
                "(PATCHED — dimensions-strip patch will be active)"
            )
        elif "cognee" in cmd.lower() and ("uvicorn" in cmd or "cognee.api" in cmd):
            print(
                "    >>> launcher: bare cognee/uvicorn "
                "(UNPATCHED — dimensions kwarg WILL reach the proxy, "
                "which can trigger the embedding_types bug)"
            )
        elif "Cognee-CodeGraph" in cmd or "app.main" in cmd:
            print("    >>> CodeGraph FastAPI server")


def _process_windows() -> list[tuple[str, str]]:
    """List ``(pid, command_line)`` on Windows.

    Tries WMIC (still present on most Windows 10/11 installs) first,
    then PowerShell's Get-CimInstance for Windows 11 builds that have
    removed WMIC.
    """
    if shutil.which("wmic"):
        out = subprocess.check_output(
            ["wmic", "process", "get", "ProcessId,CommandLine", "/format:csv"],
            text=True,
            errors="replace",
        )
        rows: list[tuple[str, str]] = []
        for line in out.splitlines():
            # WMIC CSV is: Node,CommandLine,ProcessId  (header on first row)
            parts = line.split(",", 2)
            if len(parts) != 3:
                continue
            if parts[0].strip().lower() == "node":
                continue
            cmd = parts[1].strip()
            pid = parts[2].strip()
            if cmd and pid.isdigit():
                rows.append((pid, cmd))
        return rows

    if shutil.which("powershell"):
        out = subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_Process | "
                "Select-Object ProcessId,CommandLine | "
                "ConvertTo-Csv -NoTypeInformation",
            ],
            text=True,
            errors="replace",
        )
        rows = []
        # Skip header row, parse remaining quoted-CSV lines.
        for line in out.splitlines()[1:]:
            m = re.match(r'^"(\d+)","(.*)"$', line)
            if not m:
                continue
            rows.append((m.group(1), m.group(2)))
        return rows

    raise RuntimeError(
        "neither 'wmic' nor 'powershell' is on PATH; cannot enumerate processes"
    )


def _process_posix() -> list[tuple[str, str]]:
    """List ``(pid, command_line)`` on macOS / Linux via ``ps``."""
    out = subprocess.check_output(
        ["ps", "-eo", "pid,command"],
        text=True,
        errors="replace",
    )
    rows: list[tuple[str, str]] = []
    # Skip ``PID COMMAND`` header.
    for line in out.splitlines()[1:]:
        parts = line.strip().split(None, 1)
        if len(parts) != 2:
            continue
        rows.append((parts[0], parts[1]))
    return rows


def section_envfile() -> None:
    """Print embedding-relevant lines from ``Cognee-Service/.env``."""
    _header("ENVFILE")
    # Script lives at Cognee-Service/scripts/diagnose_embedding_env.py
    # → .env is one directory up. Compute relative so the script works
    # regardless of where the repo is checked out.
    env_path = Path(__file__).resolve().parent.parent / ".env"
    print(f"  path: {env_path}")
    if not env_path.is_file():
        print("  STATUS: NOT FOUND")
        return
    print(f"  STATUS: present ({env_path.stat().st_size} bytes)")
    try:
        text = env_path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        print(f"  read failed: {exc}")
        return

    print("  embedding/LLM-related entries (secrets redacted):")
    found = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        # Strip surrounding quotes if present so the hash matches across
        # ``KEY=value`` and ``KEY="value"`` formats.
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if not _EMBED_KEY_PATTERN.search(key):
            continue
        print(f"    {key:<30} = {_redact(key, value)}")
        found += 1
    if not found:
        print("    (no embedding/LLM-related entries found)")


def section_envvars() -> None:
    """Print the same scrub against ``os.environ`` (catches injected vars)."""
    _header("ENVVARS")
    keys = sorted(k for k in os.environ if _EMBED_KEY_PATTERN.search(k))
    if not keys:
        print("  no embedding/LLM env vars set in this interpreter's environment")
        return
    for k in keys:
        print(f"  {k:<30} = {_redact(k, os.environ[k])}")


def section_patch_marker() -> None:
    """Report whether the in-process litellm.aembedding has the patches.

    Only meaningful when this script runs INSIDE the live upstream
    process (which is uncommon). In a fresh interpreter the answer is
    always "no patches active" and that's expected — we still print it
    so the diff between machines is symmetric.
    """
    _header("PATCH")
    try:
        import litellm  # type: ignore
    except Exception as exc:  # noqa: BLE001
        print(f"  litellm not importable: {exc.__class__.__name__}: {exc}")
        return
    aembed = getattr(litellm, "aembedding", None)
    if aembed is None:
        print("  litellm has no 'aembedding' attribute — unexpected")
        return
    dim_patched = bool(getattr(aembed, "_dim_strip_patched", False))
    trunc_patched = bool(getattr(aembed, "_truncate_patched", False))
    print(f"  litellm.aembedding._dim_strip_patched = {dim_patched}")
    print(f"  litellm.aembedding._truncate_patched  = {trunc_patched}")
    print(
        "  NOTE: these are normally False in a fresh diagnostic"
        " interpreter; they go True only when run from inside the live"
        " upstream's process. Compare the [PROCESS] section instead to"
        " infer whether the live server has them active."
    )


def section_summary() -> None:
    _header("SUMMARY")
    print("  Compare these across machines (diff-friendly):")
    print("    1. [VERSIONS]  -- different litellm/cognee == different proxy payloads")
    print("    2. [PROCESS]   -- both machines launching via run_upstream_cognee.py?")
    print("    3. [ENVFILE]   -- same EMBEDDING_MODEL? Same LLM_ENDPOINT?")
    print("                      Same sha256-prefix on LLM_API_KEY (== same secret)?")
    print("    4. [ENVVARS]   -- anything in process env that's NOT in the .env?")
    print()
    print("  Most common divergence we see in practice:")
    print("    * one machine launches via run_upstream_cognee.py (patched), the other")
    print("      runs bare cognee/uvicorn (unpatched). The unpatched one forwards")
    print("      dimensions=3072 to the proxy, the proxy takes its with-dimensions")
    print("      Bedrock translation branch, and that branch ships the buggy")
    print("      embedding_types: \"float\" (string) which Bedrock rejects.")


def main() -> int:
    section_host()
    section_versions()
    section_process()
    section_envfile()
    section_envvars()
    section_patch_marker()
    section_summary()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
