"""The tests of ltr8-http."""

from ltr8.http import MediaTypeFormat

# A lone surrogate is made, and never written in a source file.
LONE = chr(0xD800)
LONE_LOW = chr(0xDFFF)

# The format of no option, which every test reads with where it sets none.
STANDARD = MediaTypeFormat.STANDARD
