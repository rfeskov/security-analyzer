from __future__ import annotations

import hashlib
import json
import os
import tempfile
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from observatory.errors import SnapshotError

_SENSITIVE_QUERY_KEYS = {
    "access_token",
    "auth",
    "client_secret",
    "key",
    "signature",
    "sig",
    "token",
    "x-amz-signature",
}


def sanitize_url(url: str) -> str:
    parts = urlsplit(url)
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in _SENSITIVE_QUERY_KEYS
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


@dataclass(frozen=True)
class RawEntry:
    record_key: str
    record_type: str
    project_id: str
    source_id: str
    source_url: str
    retrieved_at: str
    http_status: int | None
    sha256: str
    storage_path: str
    api_version: str | None = None
    etag: str | None = None
    config_fingerprint: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class RawStore:
    def __init__(
        self,
        root: Path,
        run_id: str,
        config_fingerprint: str,
        entries: dict[str, RawEntry] | None = None,
    ) -> None:
        self.root = root
        self.run_id = run_id
        self.config_fingerprint = config_fingerprint
        self._entries = entries or {}
        self.manifest_path = root / "manifests" / f"{run_id}.jsonl"
        self.root.mkdir(parents=True, exist_ok=True)
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)

    @classmethod
    def start(
        cls,
        root: Path,
        config_fingerprint: str,
        resume: bool = False,
    ) -> RawStore:
        if resume and (root / "latest").exists():
            run_id = (root / "latest").read_text(encoding="utf-8").strip()
            entries = {entry.record_key: entry for entry in read_manifest(root, run_id)}
            fingerprints = {entry.config_fingerprint for entry in entries.values()}
            if fingerprints and fingerprints != {config_fingerprint}:
                raise SnapshotError("Cannot resume a snapshot with a different config or sample")
            return cls(root, run_id, config_fingerprint, entries)
        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:12]
        return cls(root, run_id, config_fingerprint)

    def has(self, record_key: str) -> bool:
        return record_key in self._entries

    def get(self, record_key: str) -> RawEntry:
        try:
            return self._entries[record_key]
        except KeyError as exc:
            raise SnapshotError(f"Missing raw record: {record_key}") from exc

    def read(self, entry: RawEntry) -> bytes:
        path = self.root / entry.storage_path
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != entry.sha256:
            raise SnapshotError(f"Raw object hash mismatch: {path}")
        return content

    def put(
        self,
        *,
        record_type: str,
        project_id: str,
        source_id: str,
        source_url: str,
        content: bytes,
        http_status: int | None,
        retrieved_at: datetime | None = None,
        api_version: str | None = None,
        etag: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> RawEntry:
        record_key = f"{record_type}:{project_id}:{source_id}"
        if record_key in self._entries:
            return self._entries[record_key]
        timestamp = (retrieved_at or datetime.now(UTC)).astimezone(UTC)
        digest = hashlib.sha256(content).hexdigest()
        relative_path = Path(record_type) / timestamp.date().isoformat() / f"{digest}.json"
        destination = self.root / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            _atomic_write(destination, content)
        entry = RawEntry(
            record_key=record_key,
            record_type=record_type,
            project_id=project_id,
            source_id=source_id,
            source_url=sanitize_url(source_url),
            retrieved_at=timestamp.isoformat(),
            http_status=http_status,
            sha256=digest,
            storage_path=relative_path.as_posix(),
            api_version=api_version,
            etag=etag,
            config_fingerprint=self.config_fingerprint,
            metadata=metadata or {},
        )
        with self.manifest_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(entry), sort_keys=True, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        _atomic_write(self.root / "latest", f"{self.run_id}\n".encode())
        self._entries[record_key] = entry
        return entry

    def put_json(self, **kwargs: Any) -> RawEntry:
        value = kwargs.pop("value")
        content = json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
        return self.put(content=content, **kwargs)


def read_manifest(root: Path, run_id: str, verify: bool = False) -> list[RawEntry]:
    path = root / "manifests" / f"{run_id}.jsonl"
    if not path.exists():
        raise SnapshotError(f"Snapshot manifest does not exist: {path}")
    entries: list[RawEntry] = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                entry = RawEntry(**json.loads(line))
            except Exception as exc:
                raise SnapshotError(
                    f"Invalid manifest entry at {path}:{line_number}: {exc}"
                ) from exc
            if verify:
                content = (root / entry.storage_path).read_bytes()
                if hashlib.sha256(content).hexdigest() != entry.sha256:
                    raise SnapshotError(f"Raw object hash mismatch: {entry.storage_path}")
            entries.append(entry)
    return entries


def latest_snapshot(root: Path, verify: bool = True) -> tuple[str, list[RawEntry]]:
    latest = root / "latest"
    if not latest.exists():
        raise SnapshotError(f"No collected snapshot found under {root}")
    run_id = latest.read_text(encoding="utf-8").strip()
    return run_id, read_manifest(root, run_id, verify=verify)


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise
