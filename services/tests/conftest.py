"""Pytest session defaults.

The pre-existing tests assert the original (legacy) over-labelled metrics, so the whole session
runs under TELEMETRY_PROFILE=legacy. Tests that need the optimized profile either build their own
metric set with ``build_metrics("optimized", registry=CollectorRegistry())`` or run the app in a
subprocess with an explicit environment, so the two profiles never share a registry.
"""

from __future__ import annotations

import os

os.environ["TELEMETRY_PROFILE"] = "legacy"
os.environ.setdefault("DISABLE_OTLP_EXPORT", "true")
os.environ.setdefault("DISABLE_HEARTBEAT", "true")
