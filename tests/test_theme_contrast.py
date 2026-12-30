"""Theme contrast tests: the colour pairs used for text must clear WCAG AA (4.5:1).

    python -m unittest tests.test_theme_contrast
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import theme as T

WHITE = "#FFFFFF"


def _channel(c):
    c /= 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def _luminance(hex_colour):
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(a, b):
    l1, l2 = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


class TestContrast(unittest.TestCase):
    def test_white_on_navy(self):
        self.assertGreaterEqual(contrast(WHITE, T.NAVY), 4.5)

    def test_blue_on_surface(self):
        self.assertGreaterEqual(contrast(T.BLUE, T.SURFACE), 4.5)

    def test_muted_on_surface(self):
        self.assertGreaterEqual(contrast(T.MUTED, T.SURFACE), 4.5)


if __name__ == "__main__":
    unittest.main()
