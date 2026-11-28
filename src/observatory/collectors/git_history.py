from __future__ import annotations

import re
import subprocess
from datetime import datetime
from pathlib import Path

from observatory.config import SampleProject
from observatory.errors import CollectionError
from observatory.schemas import CommitRecord
from observatory.storage.raw import RawStore

_RECORD_SEPARATOR = "\x1f"


def collect_git_history(
    store: RawStore,
    project: SampleProject,
    git_root: Path,
    since: datetime,
    until: datetime,
) -> None:
    key = f"git_history:{project.project_id}:commits"
    if store.has(key):
        return
    repository = git_root / re.sub(r"[^A-Za-z0-9_.-]", "_", project.project_id)
    if (repository / ".git").exists() or (repository / "HEAD").exists():
        _run_git(["git", "-C", str(repository), "fetch", "--prune", "origin"])
    else:
        repository.parent.mkdir(parents=True, exist_ok=True)
        _run_git(
            [
                "git",
                "clone",
                "--filter=blob:none",
                "--no-checkout",
                "--single-branch",
                project.repository_url,
                str(repository),
            ],
            timeout=600,
        )
    head = _run_git(["git", "-C", str(repository), "rev-parse", "origin/HEAD"]).stdout.strip()
    output = _run_git(
        [
            "git",
            "-C",
            str(repository),
            "log",
            "origin/HEAD",
            f"--since={since.isoformat()}",
            f"--until={until.isoformat()}",
            "--no-show-signature",
            "--format=%H%x1f%an%x1f%ae%x1f%aI%x1f%cI%x1f%P",
            "-z",
        ],
        timeout=300,
    ).stdout
    commits = _parse_git_log(output)
    store.put_json(
        record_type="git_history",
        project_id=project.project_id,
        source_id="commits",
        source_url=project.repository_url,
        value={
            "repository_url": project.repository_url,
            "head_commit": head,
            "commits": [commit.model_dump(mode="json") for commit in commits],
        },
        http_status=None,
        metadata={
            "since": since.isoformat(),
            "until": until.isoformat(),
            "head_commit": head,
            "branch": "origin/HEAD",
        },
    )


def _parse_git_log(output: str) -> list[CommitRecord]:
    commits: list[CommitRecord] = []
    for raw_commit in output.split("\0"):
        if not raw_commit.strip():
            continue
        fields = raw_commit.strip("\n").split(_RECORD_SEPARATOR)
        if len(fields) != 6:
            raise CollectionError("Unexpected git log record")
        sha, name, email, author_date, committer_date, parents = fields
        commits.append(
            CommitRecord(
                sha=sha,
                author_name=name,
                author_email=email,
                author_date=datetime.fromisoformat(author_date),
                committer_date=datetime.fromisoformat(committer_date),
                parents=parents.split() if parents else [],
            )
        )
    return commits


def _run_git(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(  # noqa: S603
            args,
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        if isinstance(exc.stderr, bytes):
            detail = exc.stderr.decode(errors="replace")[-500:]
        elif exc.stderr:
            detail = exc.stderr[-500:]
        else:
            detail = str(exc)
        raise CollectionError(f"Git command failed: {args[1:3]}: {detail}") from exc
