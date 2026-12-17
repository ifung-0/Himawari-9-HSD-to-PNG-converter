"""Temp segment cache management, LRU pruning, and parallel .bz2 decompression."""

from __future__ import annotations

import bz2
import os
import threading
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class CacheStats:
    temp_dir: Path
    file_count: int
    dir_count: int
    total_bytes: int
    part_files: int

    @property
    def total_gb(self) -> float:
        return self.total_bytes / float(1024**3)

    def format_summary(self) -> str:
        if self.total_bytes >= 1024**3:
            size_str = f"{self.total_bytes / (1024**3):.2f} GiB"
        elif self.total_bytes >= 1024**2:
            size_str = f"{self.total_bytes / (1024**2):.1f} MiB"
        elif self.total_bytes >= 1024:
            size_str = f"{self.total_bytes / 1024:.1f} KiB"
        else:
            size_str = f"{self.total_bytes} B"
        part_note = f" ({self.part_files} partial)" if self.part_files else ""
        return f"{size_str} across {self.file_count:,} file(s){part_note} in {self.temp_dir}"


def inspect_cache(temp_dir: Path) -> CacheStats:
    """Measure files, folders, and total size inside ``temp_dir``."""
    root = Path(temp_dir)
    if not root.exists() or not root.is_dir():
        return CacheStats(root, 0, 0, 0, 0)
    files = 0
    dirs = 0
    total = 0
    parts = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirs += len(dirnames)
        for fname in filenames:
            fpath = Path(dirpath) / fname
            try:
                st = fpath.stat()
            except OSError:
                continue
            files += 1
            total += st.st_size
            if fname.endswith(".part") or fname.endswith(".tmp"):
                parts += 1
    return CacheStats(root, files, dirs, total, parts)


def _remove_empty_dirs(root: Path) -> None:
    if not root.is_dir():
        return
    for dirpath, _dirnames, _filenames in os.walk(root, topdown=False):
        current = Path(dirpath)
        if current == root:
            continue
        try:
            current.rmdir()
        except OSError:
            pass


def prune_cache_to_budget(
    temp_dir: Path,
    max_gb: float,
    protect_paths: Iterable[Path] = (),
) -> tuple[int, int]:
    """Delete oldest files in ``temp_dir`` until usage <= ``max_gb`` (LRU by mtime).

    Returns ``(files_removed, bytes_freed)``. Does nothing when ``max_gb <= 0``.
    """
    if max_gb <= 0:
        return 0, 0
    root = Path(temp_dir)
    if not root.is_dir():
        return 0, 0

    budget_bytes = int(max_gb * (1024**3))
    protected = {Path(p).resolve() for p in protect_paths}
    entries: list[tuple[float, int, Path]] = []
    total_bytes = 0

    for dirpath, _dirnames, filenames in os.walk(root):
        for fname in filenames:
            fpath = Path(dirpath) / fname
            try:
                st = fpath.stat()
            except OSError:
                continue
            total_bytes += st.st_size
            entries.append((st.st_mtime, st.st_size, fpath))

    if total_bytes <= budget_bytes:
        return 0, 0

    entries.sort(key=lambda item: item[0])  # oldest first
    removed = 0
    freed = 0
    for _mtime, size, fpath in entries:
        if total_bytes <= budget_bytes:
            break
        try:
            if fpath.resolve() in protected:
                continue
            fpath.unlink(missing_ok=True)
            total_bytes -= size
            removed += 1
            freed += size
        except OSError:
            continue

    _remove_empty_dirs(root)
    return removed, freed


def clear_cache(temp_dir: Path, protect_paths: Iterable[Path] = ()) -> tuple[int, int]:
    """Remove all cached files inside ``temp_dir`` (except ``protect_paths``)."""
    root = Path(temp_dir)
    if not root.is_dir():
        return 0, 0
    protected = {Path(p).resolve() for p in protect_paths}
    removed = 0
    freed = 0
    for dirpath, _dirnames, filenames in os.walk(root):
        for fname in filenames:
            fpath = Path(dirpath) / fname
            try:
                if fpath.resolve() in protected:
                    continue
                size = fpath.stat().st_size
                fpath.unlink(missing_ok=True)
                removed += 1
                freed += size
            except OSError:
                continue
    _remove_empty_dirs(root)
    return removed, freed


def _decompress_one_bz2(pair: tuple[str, str]) -> tuple[str, bool, str]:
    """Top-level picklable worker for process-pool `.bz2` decompression."""
    src_str, dst_str = pair
    src = Path(src_str)
    dst = Path(dst_str)
    if dst.exists() and dst.stat().st_size > 0:
        return dst_str, False, ""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + f".{os.getpid()}.part")
    try:
        decompressor = bz2.BZ2Decompressor()
        with src.open("rb") as fin, tmp.open("wb") as fout:
            while True:
                chunk = fin.read(256 * 1024)
                if not chunk:
                    break
                data = decompressor.decompress(chunk)
                if data:
                    fout.write(data)
                while decompressor.eof:
                    unused = decompressor.unused_data
                    decompressor = bz2.BZ2Decompressor()
                    if not unused:
                        break
                    data = decompressor.decompress(unused)
                    if data:
                        fout.write(data)
        tmp.replace(dst)
        return dst_str, True, ""
    except Exception as exc:  # noqa: BLE001
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return dst_str, False, str(exc)


def parallel_decompress_bz2_files(
    pairs: list[tuple[Path, Path]],
    max_workers: int | None = None,
    cancel_event: threading.Event | None = None,
) -> list[tuple[Path, bool]]:
    """Decompress multiple local ``.bz2`` HSD segments across CPU cores.

    Uses ``ProcessPoolExecutor`` to bypass the Python GIL for CPU-bound bzip2
    decompression, falling back seamlessly to ``ThreadPoolExecutor`` if process
    spawning is unavailable.
    """
    if not pairs:
        return []
    workers = max(1, min(int(max_workers or min(4, os.cpu_count() or 2)), len(pairs)))
    str_pairs = [(str(src), str(dst)) for src, dst in pairs]

    if workers == 1:
        results: list[tuple[Path, bool]] = []
        for item in str_pairs:
            if cancel_event is not None and cancel_event.is_set():
                break
            dst_str, imported, err = _decompress_one_bz2(item)
            if err:
                raise RuntimeError(f"Failed to decompress {item[0]}: {err}")
            results.append((Path(dst_str), imported))
        return results

    def _run_pool(pool_cls):
        out: dict[str, bool] = {}
        with pool_cls(max_workers=workers) as pool:
            futures = {pool.submit(_decompress_one_bz2, item): item for item in str_pairs}
            for fut in as_completed(futures):
                if cancel_event is not None and cancel_event.is_set():
                    pool.shutdown(wait=False, cancel_futures=True)
                    break
                dst_str, imported, err = fut.result()
                if err:
                    raise RuntimeError(f"Failed to decompress {futures[fut][0]}: {err}")
                out[dst_str] = imported
        return [(Path(dst), out[dst]) for _src, dst in str_pairs if dst in out]

    try:
        return _run_pool(ProcessPoolExecutor)
    except Exception:
        return _run_pool(ThreadPoolExecutor)
