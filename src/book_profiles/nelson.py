"""Book profile: Nelson Chemistry 12 (nelson-chem12 in tutoring-sources)."""
import re

# Nelson's ArrowFont (one embedded copy, Fontographer, WinAnsi, no ToUnicode)
# draws only the equilibrium arrow, at code "e"; checked against the page
# images of p0417, p0419 and p0422.
FONT_GLYPHS = {"/ArrowFont": {0x20: " ", 0x65: "⇌"}}

# MuPDF adds no gap space after a non-ASCII character, and Nelson leaves a
# gap, not a space glyph, after its arrow.
LINE_FIXES = [(re.compile(r"⇌(?=\S)"), "⇌ ")]
