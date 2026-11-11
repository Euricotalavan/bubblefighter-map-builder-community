"""Run with python tests/test_library_setup.py; generated fixtures, no game files."""
from pathlib import Path
from contextlib import closing
import json, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import library_setup as lib

class Onboarding(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name).resolve();self.home=self.base/"home"
        self.root=self.base/"離線 庫";self.root.mkdir()
        for f in ("models","textures"):(self.root/f).mkdir()
        with closing(sqlite3.connect(self.root/"catalogue.sqlite")) as c,c:
            c.execute("CREATE TABLE entries ("+",".join(sorted(lib.COLUMNS))+")")
            c.execute("INSERT INTO entries(id,model_file,available) VALUES('UL0000001','models/piece.gz',1)")
        (self.root/"models"/"piece.gz").write_bytes(b"synthetic index-pointer fixture")
    def test_remember_reopen_and_env_override(self):
        before=(self.root/"catalogue.sqlite").read_bytes()
        self.assertEqual(lib.remember(str(self.root),self.home)["sample"],"UL0000001")
        self.assertEqual(lib.effective(self.home,{}),(str(self.root),"saved"))
        self.assertEqual(lib.effective(self.home,{"BFMB_LIBRARY":str(self.base)})[0],str(self.base))
        self.assertEqual(before,(self.root/"catalogue.sqlite").read_bytes())
    def test_invalid_reselection_keeps_previous(self):
        lib.remember(str(self.root),self.home);before=(self.home/lib.PREF).read_bytes()
        (self.base/"Packs").mkdir()
        for wrong in (self.base,self.root/"models",self.root/"catalogue.sqlite"):
            with self.assertRaises(ValueError):lib.remember(str(wrong),self.home)
        (self.root/"textures").rmdir()
        with self.assertRaisesRegex(ValueError,"textures"):lib.remember(str(self.root),self.home)
        self.assertEqual(before,(self.home/lib.PREF).read_bytes())
    def test_schema_corrupt_empty_and_missing_model(self):
        db=self.root/"catalogue.sqlite"
        (self.root/"models"/"piece.gz").unlink()
        with self.assertRaisesRegex(ValueError,"模型檔"):lib.inspect(str(self.root))
        with closing(sqlite3.connect(db)) as c,c:c.execute("UPDATE entries SET model_file='../elsewhere'")
        with self.assertRaises(ValueError):lib.inspect(str(self.root))
        with closing(sqlite3.connect(db)) as c,c:c.execute("DELETE FROM entries")
        with self.assertRaisesRegex(ValueError,"沒有可直接"):lib.inspect(str(self.root))
        with closing(sqlite3.connect(db)) as c,c:c.execute("DROP TABLE entries")
        with self.assertRaisesRegex(ValueError,"entries"):lib.inspect(str(self.root))
        db.write_bytes(b"not sqlite")
        with self.assertRaisesRegex(ValueError,"索引無法讀取"):lib.inspect(str(self.root))
    def test_default_and_unreadable_preferences(self):
        self.assertEqual(lib.effective(self.home,{})[1],"default")
        self.home.mkdir();(self.home/lib.PREF).write_text("broken","utf-8")
        self.assertEqual(lib.effective(self.home,{})[1],"default")
    def test_no_settings_in_source(self):
        with self.assertRaises(ValueError):lib.remember(str(self.root),self.root)
        self.assertFalse((self.root/lib.PREF).exists())

if __name__=="__main__":unittest.main(verbosity=2)
