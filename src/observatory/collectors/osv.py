from __future__ import annotations

from dataclasses import dataclass

from observatory.collectors.http import HttpClient
from observatory.config import SampleProject
from observatory.errors import CollectionError
from observatory.schemas import OSVRecord
from observatory.storage.raw import RawEntry, RawStore


@dataclass(frozen=True)
class CollectedOSV:
    record: OSVRecord | None
    raw_entry: RawEntry


def collect_osv(
    client: HttpClient,
    store: RawStore,
    project: SampleProject,
    ghsa_id: str,
) -> CollectedOSV:
    key = f"osv_advisory:{project.project_id}:{ghsa_id}"
    url = f"https://api.osv.dev/v1/vulns/{ghsa_id}"
    if store.has(key):
        entry = store.get(key)
    else:
        result = client.get(url, allowed_statuses=(200, 404))
        entry = store.put(
            record_type="osv_advisory",
            project_id=project.project_id,
            source_id=ghsa_id,
            source_url=result.url,
            content=result.content,
            http_status=result.status_code,
            etag=result.etag,
            api_version="1",
        )
    if entry.http_status == 404:
        return CollectedOSV(None, entry)
    if entry.http_status != 200:
        raise CollectionError(f"Cannot parse OSV response with status {entry.http_status}")
    return CollectedOSV(OSVRecord.model_validate_json(store.read(entry)), entry)
