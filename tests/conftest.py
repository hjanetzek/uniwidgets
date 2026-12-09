import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
# UW_SHOTS=DIR: PNGs of the tests that draw (ZW_SHOTS: its old name)
if os.environ.get("ZW_SHOTS"):
    os.environ.setdefault("UW_SHOTS", os.environ["ZW_SHOTS"])
