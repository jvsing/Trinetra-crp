"""Shared helpers for Phase 1 models.

The demo seed strategy documented in Phase 0 lives here so any service
or model that needs a deterministic seed can use one function and the
contract is enforced in a single place.

Contract: ``seed = sha256(f"{video_id}:{analysis_id}".encode())[:8]``
truncated to a 32-bit unsigned integer.
"""

from __future__ import annotations

import hashlib


def demo_seed(video_id: str, analysis_id: str) -> int:
    """Deterministic 32-bit seed for the demo engine.

    Spec §43 / §44: same (video_id, analysis_id) ⇒ same demo output.
    The seed space is [0, 2**32); collisions are vanishingly rare for
    the small analysis counts a research prototype handles.
    """
    digest = hashlib.sha256(f"{video_id}:{analysis_id}".encode()).digest()
    return int.from_bytes(digest[:4], "big")
