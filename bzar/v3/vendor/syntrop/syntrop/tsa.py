"""RFC 3161 independent third-party Time Stamping Authority (TSA) client and verifier.

Uses only Python 3.10+ stdlib and the system openssl ts CLI (no third-party pip packages,
no API keys, no paid services). Anchors exact 32-byte SHA-256 digests against free public
RFC 3161 TSA servers (FreeTSA with automatic fallback to DigiCert) so ledger entries cannot
be backdated by the operator.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_TSA_PROVIDERS: list[tuple[str, str]] = [
    ("freetsa", "https://freetsa.org/tsr"),
    ("digicert", "http://timestamp.digicert.com"),
]

UA = {"User-Agent": "syntrop-oracle/0.1 (+https://github.com/haynbroit-alt/SYNTROP)"}

_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}
_TS_TIME_RE = re.compile(
    r"^(?P<mon>[A-Z][a-z]{2})\s+(?P<day>\d{1,2})\s+"
    r"(?P<hour>\d{2}):(?P<minute>\d{2}):(?P<second>\d{2})(?P<frac>\.\d+)?\s+"
    r"(?P<year>\d{4})\s+(?:GMT|UTC)$"
)


def _normalize_sha256_hex(digest_hex: str) -> str:
    cleaned = re.sub(r"[\s:-]+", "", str(digest_hex)).lower()
    if not _HEX64_RE.match(cleaned):
        raise ValueError(f"Expected 64-character SHA-256 hex digest, got: {digest_hex!r}")
    return cleaned


def _parse_openssl_gmt_time(raw: str) -> str:
    """Convert OpenSSL 'Dec 20 18:50:00.619 2026 GMT' to ISO-8601 UTC without locale dependence."""
    s = raw.strip()
    m = _TS_TIME_RE.match(s)
    if not m:
        return s
    mon = _MONTHS.get(m.group("mon"))
    if mon is None:
        return s
    frac = m.group("frac") or ""
    return (
        f"{int(m.group('year')):04d}-{mon:02d}-{int(m.group('day')):02d}"
        f"T{int(m.group('hour')):02d}:{int(m.group('minute')):02d}:{int(m.group('second')):02d}{frac}Z"
    )


def build_tsq(entry_hash_hex: str, out_tsq_path: Path | str) -> Path:
    """Construct a standard RFC 3161 TimeStampReq (.tsq) over a 32-byte SHA-256 digest."""
    digest = _normalize_sha256_hex(entry_hash_hex)
    out_path = Path(out_tsq_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            "openssl", "ts", "-query",
            "-digest", digest,
            "-sha256",
            "-cert",
            "-no_nonce",
            "-out", str(out_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not out_path.exists() or out_path.stat().st_size == 0:
        raise RuntimeError(f"openssl ts -query failed (rc={proc.returncode}): {proc.stderr.strip()}")
    return out_path


def parse_tsr_text(text: str) -> dict[str, Any]:
    """Parse 'openssl ts -reply -in <file.tsr> -text' output into structured fields."""
    status = ""
    hash_algorithm = ""
    serial_number = ""
    policy_oid = ""
    tsa_gen_time_raw = ""
    tsa_name = ""
    digest_hex_chunks: list[str] = []

    lines = text.splitlines()
    in_message_data = False
    for line in lines:
        if in_message_data:
            # OpenSSL BIO_dump_indent format:
            #     0000 - c2 71 a8 44 2c 2c 1b 57-32 f2 8e 0c 06 d6 df 6d   .q.D,,.W2......m
            dump_match = re.match(r"^\s+[0-9a-fA-F]{4}\s+-\s+(.+)$", line)
            if dump_match:
                hex_part = dump_match.group(1)[:47]
                tokens = re.findall(r"[0-9a-fA-F]{2}", hex_part)
                digest_hex_chunks.extend(tokens)
                continue
            colon_match = re.match(r"^\s+([0-9a-fA-F]{2}(?::[0-9a-fA-F]{2})+):?\s*$", line)
            if colon_match:
                digest_hex_chunks.extend(colon_match.group(1).split(":"))
                continue
            in_message_data = False

        stripped = line.strip()
        if stripped.startswith("Status:"):
            status = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Hash Algorithm:"):
            hash_algorithm = stripped.split(":", 1)[1].strip().lower()
        elif stripped.startswith("Message data:"):
            rest = stripped.split(":", 1)[1].strip()
            if rest:
                digest_hex_chunks.extend(re.findall(r"[0-9a-fA-F]{2}", rest))
            else:
                in_message_data = True
        elif stripped.startswith("Serial number:"):
            serial_number = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Policy OID:"):
            policy_oid = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Time stamp:"):
            tsa_gen_time_raw = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("TSA:"):
            tsa_name = stripped.split(":", 1)[1].strip()

    message_digest = "".join(digest_hex_chunks).lower()
    status_norm = status.rstrip(".").strip().lower()
    return {
        "status": status,
        "status_granted": status_norm == "granted",
        "hash_algorithm": hash_algorithm,
        "message_digest": message_digest,
        "serial_number": serial_number,
        "policy_oid": policy_oid,
        "tsa_gen_time_raw": tsa_gen_time_raw,
        "tsa_gen_time_utc": _parse_openssl_gmt_time(tsa_gen_time_raw) if tsa_gen_time_raw else "",
        "tsa_name": tsa_name,
    }


def verify_rfc3161_token(tsr_path: Path | str, expected_digest_hex: str) -> tuple[bool, dict[str, Any]]:
    """Verify an RFC 3161 .tsr reply via 'openssl ts -reply -text' against an expected SHA-256 digest."""
    expected = _normalize_sha256_hex(expected_digest_hex)
    path = Path(tsr_path)
    if not path.exists() or path.stat().st_size == 0:
        return False, {
            "tsr_path": str(path),
            "expected_digest": expected,
            "errors": [f"TSR file missing or empty: {path}"],
        }

    proc = subprocess.run(
        ["openssl", "ts", "-reply", "-in", str(path), "-text"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return False, {
            "tsr_path": str(path),
            "expected_digest": expected,
            "errors": [f"openssl ts -reply failed (rc={proc.returncode}): {proc.stderr.strip()}"],
        }

    parsed = parse_tsr_text(proc.stdout)
    errors: list[str] = []
    if not parsed["status_granted"]:
        errors.append(f"TSA status not Granted: {parsed['status']!r}")
    if parsed["hash_algorithm"] not in ("sha256", "sha-256"):
        errors.append(f"Unexpected hash algorithm: {parsed['hash_algorithm']!r}")
    digest_match = parsed["message_digest"] == expected
    if not digest_match:
        errors.append(
            f"Digest mismatch: token has {parsed['message_digest']!r}, expected {expected!r}"
        )
    if not parsed["tsa_gen_time_utc"]:
        errors.append("Missing TSA Time stamp field")

    tsr_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    info = {
        **parsed,
        "expected_digest": expected,
        "digest_match": digest_match,
        "tsr_path": str(path),
        "tsr_sha256": tsr_sha256,
        "errors": errors,
    }
    return (not errors), info


def _post_tsq(url: str, tsq_bytes: bytes, timeout: float) -> bytes:
    req = urllib.request.Request(
        url,
        data=tsq_bytes,
        headers={
            "Content-Type": "application/timestamp-query",
            "Accept": "application/timestamp-reply",
            **UA,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def request_rfc3161_timestamp(
    entry_hash_hex: str,
    out_tsr_path: Path | str,
    providers: list[tuple[str, str]] | None = None,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """Request and verify an RFC 3161 timestamp token (.tsr) for a SHA-256 entry_hash."""
    digest = _normalize_sha256_hex(entry_hash_hex)
    out_path = Path(out_tsr_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    provider_list = providers if providers is not None else DEFAULT_TSA_PROVIDERS
    if not provider_list:
        raise ValueError("At least one TSA provider must be configured")

    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="syntrop_tsa_") as tmp_dir:
        tsq_path = build_tsq(digest, Path(tmp_dir) / "request.tsq")
        tsq_bytes = tsq_path.read_bytes()

        for provider_name, url in provider_list:
            cand_path = Path(tmp_dir) / f"{provider_name}.tsr"
            try:
                tsr_bytes = _post_tsq(url, tsq_bytes, timeout=timeout)
                if not tsr_bytes:
                    raise RuntimeError("Empty TSA HTTP response")
                cand_path.write_bytes(tsr_bytes)
                ok, info = verify_rfc3161_token(cand_path, digest)
                if not ok:
                    raise RuntimeError("; ".join(info.get("errors", ["verification failed"])))
                out_path.write_bytes(tsr_bytes)
                return {
                    "provider": provider_name,
                    "tsa_url": url,
                    "entry_hash": digest,
                    "tsr_path": str(out_path),
                    "tsr_sha256": info["tsr_sha256"],
                    "tsa_gen_time_utc": info["tsa_gen_time_utc"],
                    "tsa_gen_time_raw": info["tsa_gen_time_raw"],
                    "serial_number": info["serial_number"],
                    "status": "granted",
                }
            except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
                errors.append(f"{provider_name} ({url}): {exc}")

    raise RuntimeError("All RFC 3161 TSA providers failed: " + "; ".join(errors))
