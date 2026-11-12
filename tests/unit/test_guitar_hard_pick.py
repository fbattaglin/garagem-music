"""The band's chorus and the imported guitar's hard pick, held together (ADR-031).

The band decides how hard a strum is written (`engines/guitar.py`). The import decides which
sample a velocity plays (`scripts/import_garageband.py`). Neither can import the other, and
for all of Phase 8 they disagreed: a chorus was written at 100 and the hard pick began at 122.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from garagem.engines import guitar

ROOT = Path(__file__).resolve().parents[2]


def test_a_chorus_is_written_where_the_imported_guitar_is_hard_picked() -> None:
    """Move the band's velocities and this fails until the presets' line moves with them."""
    path = ROOT / "scripts" / "import_garageband.py"
    spec = importlib.util.spec_from_file_location("import_garageband", path)
    assert spec is not None and spec.loader is not None
    importer = importlib.util.module_from_spec(spec)
    sys.modules["import_garageband"] = importer
    spec.loader.exec_module(importer)
    bridge = guitar.BASE_VELOCITY + guitar.DYN_VELOCITY * guitar.MUTED_DYN
    chorus = guitar.BASE_VELOCITY + guitar.DYN_VELOCITY * guitar.SUSTAIN_DYN
    assert bridge < importer.DEFAULT_HARD_FROM <= chorus
    assert importer.DEFAULT_PALM_MUTE_BELOW < importer.DEFAULT_HARD_FROM
