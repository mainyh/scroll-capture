"""Every license text named in THIRD_PARTY_NOTICES.md is in licenses/, and the other way round."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_notices_match_license_files():
    table = [ln for ln in (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8").splitlines() if ln.startswith("|")]
    named = set(re.findall(r"`([\w.-]+\.txt)`", "\n".join(table))) - {"OFL.txt"}   # kept with the fonts
    assert named == {p.name for p in (ROOT / "licenses").iterdir()}
