import re
from pathlib import Path
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
def test_readme_graphics():
    text=(ROOT/"README.md").read_text()
    refs=re.findall(r"!\[[^\]]+\]\((docs/[^)]+\.svg)\)",text)
    assert len(refs)>=15
    for ref in refs:
        root=ET.parse(ROOT/ref).getroot()
        assert root.tag=="{http://www.w3.org/2000/svg}svg"
        assert root.get("width") and root.get("height")
