import unittest

from desktopctl.desktop_entry import ParseError, parse

SAMPLE = """\
# leading comment
[Desktop Entry]
Type=Application
Name = Foo
Name[de]=Fuh
# a comment
Exec=foo %U

[Desktop Action new]
Name=New
"""


class ParseTest(unittest.TestCase):
    def test_roundtrip_is_exact(self):
        self.assertEqual(parse(SAMPLE).render(), SAMPLE)

    def test_groups_and_keys(self):
        entry = parse(SAMPLE)
        self.assertEqual([g.name for g in entry.groups], ["Desktop Entry", "Desktop Action new"])
        group = entry.group("Desktop Entry")
        self.assertEqual(group.find("Name").value, "Foo")
        self.assertEqual(group.find("Name[de]").value, "Fuh")
        self.assertIsNone(group.find("Missing"))

    def test_set_keeps_position_and_appends_new(self):
        entry = parse(SAMPLE)
        group = entry.group("Desktop Entry")
        group.set("Name", "Bar")
        group.set("Terminal", "false")
        lines = entry.render().splitlines()
        self.assertEqual(lines[3], "Name=Bar")
        self.assertEqual(lines[lines.index("Exec=foo %U") + 1], "Terminal=false")

    def test_reset_key_is_omitted(self):
        entry = parse(SAMPLE)
        entry.group("Desktop Entry").set("Exec", None)
        self.assertNotIn("Exec", entry.render())

    def test_add_group_separates_with_blank_line(self):
        entry = parse("[A]\nK=v\n")
        entry.add_group("B").set("X", "1")
        self.assertEqual(entry.render(), "[A]\nK=v\n\n[B]\nX=1\n")

    def test_lenient_keeps_garbage(self):
        text = "garbage\n[Desktop Entry]\nnot a key line\nbad key!=x\n"
        self.assertEqual(parse(text).render(), text)

    def test_strict_errors(self):
        for text in ("Name=x\n", "[Desktop Entry]\nnonsense\n", "[Desktop Entry]\nbad key=x\n", "[Bad\n"):
            with self.subTest(text=text), self.assertRaises(ParseError):
                parse(text, strict=True, filename="drop.conf")

    def test_strict_error_message(self):
        with self.assertRaises(ParseError) as cm:
            parse("# c\n\nName=x\n", strict=True, filename="drop.conf")
        self.assertTrue(str(cm.exception).startswith("drop.conf:3: "))


if __name__ == "__main__":
    unittest.main()
