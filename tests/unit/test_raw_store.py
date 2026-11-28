from __future__ import annotations

import json
from datetime import UTC, datetime

from observatory.storage.raw import RawStore, latest_snapshot, sanitize_url


def test_raw_store_deduplicates_content_and_resumes(tmp_path):
    store = RawStore.start(tmp_path, "fingerprint")
    timestamp = datetime(2024, 1, 1, tzinfo=UTC)
    first = store.put(
        record_type="example",
        project_id="project",
        source_id="one",
        source_url="https://example.test/data?token=secret&page=1",
        content=b'{"value":1}',
        http_status=200,
        retrieved_at=timestamp,
    )
    second = store.put(
        record_type="example",
        project_id="project",
        source_id="two",
        source_url="https://example.test/data?token=secret&page=1",
        content=b'{"value":1}',
        http_status=200,
        retrieved_at=timestamp,
    )
    assert first.sha256 == second.sha256
    assert first.storage_path == second.storage_path
    assert first.source_url == "https://example.test/data?page=1"
    assert len(list(tmp_path.rglob("*.json"))) == 1

    resumed = RawStore.start(tmp_path, "fingerprint", resume=True)
    key = first.record_key
    assert resumed.get(key) == first
    run_id, entries = latest_snapshot(tmp_path)
    assert run_id == store.run_id
    assert len(entries) == 2
    assert json.loads(resumed.read(first)) == {"value": 1}


def test_resume_rejects_changed_fingerprint(tmp_path):
    store = RawStore.start(tmp_path, "old")
    store.put_json(
        record_type="example",
        project_id="project",
        source_id="one",
        source_url="https://example.test",
        value={"value": 1},
        http_status=200,
    )
    try:
        RawStore.start(tmp_path, "new", resume=True)
    except Exception as exc:
        assert "different config" in str(exc)
    else:
        raise AssertionError("changed fingerprint was accepted")


def test_sanitize_url_removes_sensitive_values():
    assert sanitize_url("https://example.test/?access_token=x&a=1#fragment") == (
        "https://example.test/?a=1"
    )
