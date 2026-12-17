"""Multi-product / multi-region batch queue sharing the downloaded segment cache."""

from __future__ import annotations

import gc
import threading
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable


@dataclass(frozen=True)
class BatchJob:
    label: str
    overrides: dict[str, Any] = field(default_factory=dict)


@dataclass
class BatchResult:
    outputs: list[Path] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def build_product_batch_jobs(
    products: list[str],
    regions: list[str] | None = None,
    area_presets: dict[str, Any] | None = None,
) -> list[BatchJob]:
    """Create ``BatchJob`` entries for every ``(product, region)`` combination."""
    jobs: list[BatchJob] = []
    region_list = regions or [""]
    for product in products:
        for region in region_list:
            overrides: dict[str, Any] = {"composite_choice": product}
            if region and area_presets and region in area_presets:
                preset = area_presets[region]
                if isinstance(preset, (tuple, list)) and len(preset) == 4:
                    min_lat, max_lat, min_lon, max_lon = preset
                else:
                    min_lat = preset.min_lat
                    max_lat = preset.max_lat
                    min_lon = preset.min_lon
                    max_lon = preset.max_lon
                overrides.update(
                    map_view="flat",
                    flat_min_lat=float(min_lat),
                    flat_max_lat=float(max_lat),
                    flat_min_lon=float(min_lon),
                    flat_max_lon=float(max_lon),
                )
                label = f"{product} @ {region}"
            else:
                label = product
            jobs.append(BatchJob(label=label, overrides=overrides))
    return jobs


def run_batch_queue(
    processor_mod: Any,
    base_config: Any,
    jobs: list[BatchJob],
    progress: Callable[[str, int | None, int | None], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> BatchResult:
    """Execute queued render jobs sequentially while reusing shared temp segments."""
    result = BatchResult()
    total = len(jobs)
    if total == 0:
        return result

    for idx, job in enumerate(jobs, start=1):
        if cancel_event is not None and cancel_event.is_set():
            break
        if progress is not None:
            progress(f"Batch {idx}/{total}: {job.label}", idx - 1, total)

        # Give each batch job a unique suffix if overrides include a region so
        # multiple crops of the same scan & product never overwrite each other.
        overrides = dict(job.overrides)
        if "output_template" not in overrides and total > 1:
            safe_tag = "".join(ch if ch.isalnum() else "_" for ch in job.label).strip("_")[:36]
            base_tpl = getattr(base_config, "output_template", processor_mod.OUTPUT_TEMPLATE)
            if safe_tag and safe_tag not in base_tpl:
                overrides["output_template"] = f"{base_tpl}_batch{idx}"

        job_cfg = replace(base_config, **overrides)

        def job_progress(msg: str, cur: int | None, tot: int | None) -> None:
            if progress is not None:
                progress(f"[{idx}/{total} {job.label}] {msg}", cur, tot)

        try:
            outs = processor_mod.run(job_cfg, progress=job_progress, cancel_event=cancel_event)
            result.outputs.extend(Path(p) for p in outs)
        except processor_mod.ProcessingCancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - continue remaining batch jobs
            result.errors.append((job.label, str(exc)))
        finally:
            gc.collect()

    if progress is not None:
        progress(f"Batch complete ({len(result.outputs)} output(s), {len(result.errors)} error(s))", total, total)
    return result
