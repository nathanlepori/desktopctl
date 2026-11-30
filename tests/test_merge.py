import unittest

from desktopctl.desktop_entry import parse
from desktopctl.merge import merge, split_list

ORIGINAL = """\
[Desktop Entry]
Name=Foo
Name[de]=Fuh
Exec=foo %U
Categories=Utility;Development
Keywords[de]=a;b;
"""


def run(*dropins: str) -> str:
    return merge(parse(ORIGINAL), [parse(d, strict=True) for d in dropins]).render()


class SplitListTest(unittest.TestCase):
    def test_split(self):
        self.assertEqual(split_list("a;b;"), ["a", "b"])
        self.assertEqual(split_list("a;b"), ["a", "b"])
        self.assertEqual(split_list(r"a\;b;c;"), [r"a\;b", "c"])
        self.assertEqual(split_list(""), [])


class MergeTest(unittest.TestCase):
    def test_scalar_replaced_in_place(self):
        out = run("[Desktop Entry]\nExec=bar %U\n")
        self.assertIn("\nExec=bar %U\n", out)
        self.assertNotIn("foo", out)

    def test_localized_keys_are_independent(self):
        out = run("[Desktop Entry]\nName=Bar\n")
        self.assertIn("Name=Bar\n", out)
        self.assertIn("Name[de]=Fuh\n", out)

    def test_list_appends(self):
        out = run("[Desktop Entry]\nCategories=Network;\n")
        self.assertIn("Categories=Utility;Development;Network;\n", out)

    def test_localized_list_appends(self):
        out = run("[Desktop Entry]\nKeywords[de]=c;\n")
        self.assertIn("Keywords[de]=a;b;c;\n", out)

    def test_empty_then_value_replaces_list(self):
        out = run("[Desktop Entry]\nCategories=\nCategories=Game;\n")
        self.assertIn("Categories=Game;\n", out)
        self.assertNotIn("Utility", out)

    def test_reset_across_dropins(self):
        out = run("[Desktop Entry]\nCategories=\n", "[Desktop Entry]\nCategories=Game;\n")
        self.assertIn("Categories=Game;\n", out)

    def test_empty_alone_removes_key(self):
        out = run("[Desktop Entry]\nExec=\nCategories=\n")
        self.assertNotIn("Exec", out)
        self.assertNotIn("Categories", out)

    def test_new_key_and_group(self):
        out = run("[Desktop Entry]\nTerminal=true\n[Desktop Action x]\nName=X\n")
        self.assertIn("Keywords[de]=a;b;\nTerminal=true\n", out)
        self.assertTrue(out.endswith("\n\n[Desktop Action x]\nName=X\n"))

    def test_later_dropin_wins(self):
        out = run("[Desktop Entry]\nName=A\n", "[Desktop Entry]\nName=B\n")
        self.assertIn("Name=B\n", out)

    def test_new_list_key_gets_trailing_semicolon(self):
        out = run("[Desktop Entry]\nMimeType=text/plain\n")
        self.assertIn("MimeType=text/plain;\n", out)

    def test_original_untouched(self):
        original = parse(ORIGINAL)
        merge(original, [parse("[Desktop Entry]\nName=X\n", strict=True)])
        self.assertEqual(original.render(), ORIGINAL)


if __name__ == "__main__":
    unittest.main()
