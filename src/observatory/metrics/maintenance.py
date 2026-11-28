from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from observatory.schemas import CommitRecord


@dataclass(frozen=True)
class MaintenanceMetrics:
    commit_count: int
    active_contributors: int
    hhi: float | None
    top_1_share: float | None
    top_5_share: float | None
    contributors_to_50pct: int | None


def normalize_identity(
    commit: CommitRecord,
    identity_map: dict[str, str] | None = None,
) -> tuple[str, str]:
    email = commit.author_email.strip().lower()
    name = commit.author_name.strip()
    mapped = (identity_map or {}).get(email)
    if mapped:
        return mapped, "configured_alias"
    if email.endswith("@users.noreply.github.com"):
        local = email.removesuffix("@users.noreply.github.com")
        login = local.split("+", 1)[-1].lower()
        return f"github:{login}", "github_noreply"
    if email:
        return f"email:{email}", "normalized_email"
    return f"name:{name.casefold()}", "name_fallback"


def is_bot(commit: CommitRecord, configured_logins: list[str]) -> bool:
    values = {commit.author_name.lower(), commit.author_email.lower()}
    configured = {login.lower() for login in configured_logins}
    return any(value in configured or value.endswith("[bot]") for value in values) or any(
        f"{login}@users.noreply.github.com" in commit.author_email.lower()
        or f"+{login}@users.noreply.github.com" in commit.author_email.lower()
        for login in configured
    )


def calculate_maintenance_metrics(
    commits: list[CommitRecord],
    start: datetime,
    end: datetime,
    *,
    merge_policy: Literal["include", "exclude"] = "include",
    exclude_bots: bool = True,
    bot_logins: list[str] | None = None,
    identity_map: dict[str, str] | None = None,
) -> MaintenanceMetrics:
    start_utc = start.astimezone(UTC)
    end_utc = end.astimezone(UTC)
    identities: list[str] = []
    for commit in commits:
        timestamp = commit.author_date.astimezone(UTC)
        if not start_utc <= timestamp < end_utc:
            continue
        if merge_policy == "exclude" and commit.is_merge:
            continue
        if exclude_bots and is_bot(commit, bot_logins or []):
            continue
        identity, _ = normalize_identity(commit, identity_map)
        identities.append(identity)
    counts = Counter(identities)
    total = sum(counts.values())
    if total == 0:
        return MaintenanceMetrics(0, 0, None, None, None, None)
    shares = sorted((count / total for count in counts.values()), reverse=True)
    cumulative = 0.0
    contributors_to_50 = 0
    for share in shares:
        cumulative += share
        contributors_to_50 += 1
        if cumulative >= 0.5:
            break
    return MaintenanceMetrics(
        commit_count=total,
        active_contributors=len(counts),
        hhi=sum(share * share for share in shares),
        top_1_share=shares[0],
        top_5_share=sum(shares[:5]),
        contributors_to_50pct=contributors_to_50,
    )
