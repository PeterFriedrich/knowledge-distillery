"""Book profile: Nelson Chemistry 11 (nelson-chem11 in tutoring-sources).

Extraction uses the shared Nelson maps. The PDF has a real outline but no
page labels, and the printed page drifts from the PDF page (0 to 39 through
the book), so it is read from the running header: the first line of an even
page starts with it ("12 Chapter 1"), an odd page's ends with it ("The Nature
of Matter 13").
"""
import re

from book_profiles.nelson import FONT_GLYPHS as NELSON_GLYPHS, LINE_FIXES  # noqa: F401
from extract_text import DROP

# EuropeanPi-Two (one copy, codes from its /Differences) draws only the tall
# brace beside the lists on p0518, which carries no text.
FONT_GLYPHS = {**NELSON_GLYPHS, "/EuropeanPi-Two": {0x01: " ", 0x02: DROP}}

PRINTED_PAGE = re.compile(r"^(\d{1,3}) \D|\D (\d{1,3})$")
