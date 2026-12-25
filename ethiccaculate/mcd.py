from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

from .six_axes import SixAxisSnapshot

# A snapshot_id becomes a filename, so it is restricted to a single safe
# path component: no separators, no leading dot, no "..", bounded length.
_SNAPSHOT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def _validate_snapshot_id(snapshot_id: object) -> str:
    if not isinstance(snapshot_id, str) or not _SNAPSHOT_ID_RE.match(snapshot_id) or ".." in snapshot_id:
        raise ValueError(
            "snapshot_id must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ "
            f"and contain no '..', got {snapshot_id!r}"
        )
    return snapshot_id


def persist_snapshots(snapshots: list[dict], directory: str | Path) -> list[Path]:
    """Write snapshots as ``<snapshot_id>.json`` files, fail-closed.

    Guarantees:
    - ``snapshot_id`` is strictly validated (no path traversal, no absolute
      paths, no separators); a missing id keeps the legacy ``snap-<n>``
      default, a present-but-invalid id raises ``ValueError``.
    - Every destination's resolved parent must be the resolved target
      directory.
    - Existing files are never overwritten: duplicate ids within the batch
      raise ``ValueError`` and a pre-existing destination raises
      ``FileExistsError``.  All snapshots are validated and serialized
      (rejecting NaN/inf via ``allow_nan=False``) before any file is
      written, and each file is published atomically via a temp file in
      the same directory plus ``os.link`` (which fails if the destination
      appeared in the meantime).
    """
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    resolved_dir = target_dir.resolve()

    prepared: list[tuple[Path, Path, str]] = []
    seen_ids: set[str] = set()
    for index, snapshot in enumerate(snapshots):
        if not isinstance(snapshot, dict):
            raise ValueError(f"snapshot at index {index} must be a dict, got {type(snapshot).__name__}")
        raw_id = snapshot.get("snapshot_id", f"snap-{index}")
        snapshot_id = _validate_snapshot_id(raw_id)
        if snapshot_id in seen_ids:
            raise ValueError(f"duplicate snapshot_id in batch: {snapshot_id!r}")
        seen_ids.add(snapshot_id)
        path = resolved_dir / f"{snapshot_id}.json"
        if path.parent != resolved_dir:
            raise ValueError(f"snapshot path escapes target directory: {snapshot_id!r}")
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"refusing to overwrite existing snapshot: {path}")
        payload = json.dumps(snapshot, indent=2, allow_nan=False)
        prepared.append((path, target_dir / f"{snapshot_id}.json", payload))

    paths: list[Path] = []
    for path, display_path, payload in prepared:
        fd, tmp_name = tempfile.mkstemp(dir=resolved_dir, prefix=".snapshot-", suffix=".tmp")
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            # Atomic no-overwrite publish: link fails if destination exists.
            os.link(tmp_path, path)
        finally:
            tmp_path.unlink(missing_ok=True)
        paths.append(display_path)
    return paths


def load_snapshots(directory: str | Path) -> list[SixAxisSnapshot]:
    target_dir = Path(directory)
    snapshots: list[SixAxisSnapshot] = []
    for path in sorted(target_dir.glob("*.json")):
        snapshots.append(SixAxisSnapshot.from_dict(json.loads(path.read_text(encoding="utf-8"))))
    return snapshots


def replay_snapshots(
    snapshots: list[SixAxisSnapshot],
    start: int = 0,
    stop: int | None = None,
) -> list[dict[str, object]]:
    if start < 0 or (stop is not None and stop < 0):
        raise ValueError("start/stop must be non-negative")
    window = snapshots[start:stop]
    return [
        {
            "snapshot_id": snapshot.snapshot_id,
            "event_id": snapshot.event_id,
            "timestamp": snapshot.timestamp,
            "ranking": list(snapshot.assessment.ranking),
            "commit_domain": snapshot.assessment.commit_domain,
            "notes": list(snapshot.assessment.notes),
        }
        for snapshot in window
    ]
