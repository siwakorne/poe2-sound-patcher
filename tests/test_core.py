import sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core

NEVERSINK = '''# header

Show # $type->currency $tier->s
\tClass == "Stackable Currency"
\tBaseType == "Divine Orb" "Mirror of Kalandra" "Orb of Annulment"
\tSetFontSize 45
\tPlayAlertSound 6 300

Hide # $type->currency $tier->z
\tBaseType == "Scroll of Wisdom" "Alchemy Shard"
'''

class CoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old_dir, self.dest = Path(self.tmp.name, "old"), Path(self.tmp.name, "game")
        (self.old_dir / "POE2_Sounds").mkdir(parents=True)
        (self.old_dir / "POE2_Sounds/have.wav").write_bytes(b"x")

    def old(self, text):
        path = self.old_dir / "mine.filter"
        path.write_text(text, "utf-8")
        return str(path)

    def names(self, text):
        return [core.base_names(b)[2] for b in core.parse(text)[1]]

    def test_neversink_only_changes_nothing(self):
        text, report = core.by_name("", NEVERSINK, self.dest)
        self.assertEqual((text, report["mode"]), (NEVERSINK, "plain"))

    def test_split_puts_item_first_and_keeps_the_block(self):
        text = core.split_names(NEVERSINK, ["Divine Orb", "Alchemy Shard"])
        self.assertEqual([n[0] for n in self.names(text)], ["Divine Orb", "Divine Orb", "Alchemy Shard", "Scroll of Wisdom"])
        self.assertIn("PlayAlertSound 6 300", "\n".join(core.parse(text)[1][0]))
        self.assertTrue(core.parse(text)[1][2][0].startswith("Hide"))

    def test_sound_on_split_item_leaves_others_alone(self):
        text = core.split_names(NEVERSINK, ["Divine Orb"])
        key = core.list_styles(text)[0]["key"]
        out = core.apply_styles(text, core.clean_styles({key: {"sound": "POE2_Sounds/have.wav"}}))
        first, second = core.parse(out)[1][:2]
        self.assertIn('\tCustomAlertSoundOptional "POE2_Sounds/have.wav" 300', first)
        self.assertNotIn("\tPlayAlertSound 6 300", first)
        self.assertIn("\tPlayAlertSound 6 300", second)

    def test_missing_sounds_are_skipped(self):
        old = self.old('Show\n\tBaseType == "Divine Orb"\n\tCustomAlertSoundOptional "POE2_Sounds/have.wav" 300\n\n'
                       'Show\n\tBaseType == "Mirror of Kalandra"\n\tDisableDropSound\n\tCustomAlertSoundOptional "POE2_Sounds/gone.wav" 300\n')
        for build in (core.by_name, core.build):
            text, report = build(old, NEVERSINK, self.dest)
            self.assertEqual(report["skipped"], ["POE2_Sounds/gone.wav"])
            self.assertIn("have.wav", text)
            self.assertNotIn("gone.wav", text)

    def test_export_copies_sounds_and_makes_backup(self):
        old = self.old('Show\n\tBaseType == "Divine Orb"\n\tCustomAlertSoundOptional "POE2_Sounds/have.wav" 300\n')
        core.export(old, "one\n", self.dest)
        core.export(old, "two\n", self.dest)
        self.assertTrue((self.dest / "POE2_Sounds/have.wav").is_file())
        self.assertEqual((self.dest / core.OUT_NAME).read_text("utf-8"), "two\n")
        self.assertEqual((self.dest / f"{core.OUT_NAME}.bak").read_text("utf-8"), "one\n")

    def test_upload_never_overwrites(self):
        self.assertEqual(core.add_sound("a.wav", b"1", self.dest), "POE2_Sounds/a.wav")
        self.assertEqual(core.add_sound("../a.wav", b"2", self.dest), "POE2_Sounds/a-1.wav")
        self.assertEqual((self.dest / "POE2_Sounds/a.wav").read_bytes(), b"1")
        with self.assertRaises(ValueError):
            core.add_sound("a.exe", b"", self.dest)

    def test_bad_style_values_are_dropped(self):
        self.assertEqual(core.clean_styles({"k": {"size": 99, "text": "red", "sound": 'POE2_Sounds/a"\nHide.wav'}}), {})

class FollowedTest(unittest.TestCase):
    HEAD = "# NeverSink's Indepth Loot Filter - for Path of Exile 2\n# VERSION:  1.0.3b.2026.363.17\n# TYPE:     6-UBER-PLUS-STRICT\n"

    def test_finds_neversink_among_online_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp, "OnlineFilters")
            folder.mkdir()
            self.assertEqual(core.followed(Path(tmp)), {})
            (folder / "abc").write_text("#name:My NeverSink\n" + self.HEAD + NEVERSINK, "utf-8")
            (folder / "xyz").write_text("#name:Someone else\nShow\n", "utf-8")
            found = core.followed(Path(tmp))
            self.assertEqual(list(found), [6])
            self.assertEqual((found[6]["name"], found[6]["day"]), ("My NeverSink (6-UBER-PLUS-STRICT)", "29/12/2026"))
            self.assertIn("Divine Orb", core.load(found[6]))

    def test_style_stays_on_its_tier_when_items_move(self):
        newer = NEVERSINK.replace(' "Orb of Annulment"', ' "Perfect Exalted Orb"')
        old_key, new_key = core.list_styles(NEVERSINK)[0]["key"], core.list_styles(newer)[0]["key"]
        styles, marks = core.rekey({old_key: {"size": 40}}, {}, NEVERSINK)
        self.assertEqual(core.rekey(styles, marks, newer)[0], {new_key: {"size": 40}})

if __name__ == "__main__":
    unittest.main()
