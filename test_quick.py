#!/usr/bin/env python3
"""Quick smoke test of key functions."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import himawari_lowram_processor as p

print(f"APP_VERSION = {p.APP_VERSION}")
assert p.APP_VERSION == "2026.08.04.00", f"Expected 2026.08.04.00, got {p.APP_VERSION}"

# Test snapped_quality_resolution_for
print(f"snapped(0.05) = {p.snapped_quality_resolution_for(0.05)}")
assert p.snapped_quality_resolution_for(0.05) == 0.05

# 0.029 is slightly below 0.03 (High), so the finest coarser-or-equal preset is High=0.03
print(f"snapped(0.029) = {p.snapped_quality_resolution_for(0.029)}")
assert abs(p.snapped_quality_resolution_for(0.029) - 0.03) < 1e-4, "Should snap to 0.03"
# 0.014 is slightly below 0.015 (Very High), should snap to Very High
print(f"snapped(0.014) = {p.snapped_quality_resolution_for(0.014)}")
assert abs(p.snapped_quality_resolution_for(0.014) - 0.015) < 1e-4, "Should snap to 0.015"

print(f"snapped(0.2) = {p.snapped_quality_resolution_for(0.2)}")
assert p.snapped_quality_resolution_for(0.2) is None, "No preset coarser than 0.05"

# Test output_quality_for_resolution
print(f"quality(0.05) = {p.output_quality_for_resolution(0.05)}")
assert p.output_quality_for_resolution(0.05) == "Standard"
print(f"quality(0.030000001) = {p.output_quality_for_resolution(0.030000001)}")
assert p.output_quality_for_resolution(0.030000001) == "High"
print(f"quality(0.0432) = {p.output_quality_for_resolution(0.0432)}")
assert p.output_quality_for_resolution(0.0432) == "Custom"

# Test flat_map_pixel_budget
config = p.ProcessorConfig(ram_limit_gb=12.0, max_flat_map_pixels=0)
budget = p.flat_map_pixel_budget(config)
print(f"budget(12 GiB, auto) = {budget:,}")
assert budget == 200_000_000  # 12 GiB => tier >=16 gives 200M

config2 = p.ProcessorConfig(ram_limit_gb=12.0, max_flat_map_pixels=50_000_000)
budget2 = p.flat_map_pixel_budget(config2)
print(f"budget(12 GiB, explicit 50M) = {budget2:,}")
assert budget2 == 50_000_000

# Test flat_resolution_for_budget coarsens and snaps
fitted, adjusted = p.flat_resolution_for_budget(-60, 60, 80, 200, 0.005, max_pixels=10_000_000)
print(f"coarsened from 0.005: {fitted} (adjusted={adjusted})")
assert adjusted
assert fitted > 0.005
h, w = p.flat_map_shape(-60, 60, 80, 200, fitted)
assert h * w <= 10_000_000, f"Got {h*w:,} which exceeds budget"
# After snapping, output_quality should return a named preset
quality = p.output_quality_for_resolution(fitted)
print(f"  quality after coarsen: {quality}")
assert quality != "Custom", f"Expected a preset, got Custom (fitted={fitted})"

print("\nAll smoke tests passed!")
