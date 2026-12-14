import sqlite3
import subprocess
import unittest
from contextlib import closing

from support import Case, lot, order


class Storage(Case):
    def refused(self, path):
        original = path.read_bytes()
        process = self.launch(path)
        try:
            out, error = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            self.fail("accepted unrelated file")
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(out, "")
        self.assertTrue(error)
        self.assertEqual(path.read_bytes(), original)

    def test_protect_foreign_data(self):
        other = self.file.with_name("other.db")
        other.write_bytes(b"an unrelated local file")
        self.refused(other)
        lookalike = self.file.with_name("similar.db")
        with closing(sqlite3.connect(lookalike)) as db:
            db.execute("CREATE TABLE orders(tenant TEXT, id TEXT, body TEXT, PRIMARY KEY(tenant,id))")
            db.execute("INSERT INTO orders VALUES ('red','o','local sample')")
            db.commit()
        self.refused(lookalike)
        # An altered schema is refused even if the file has the application marker.
        self.stop()
        with closing(sqlite3.connect(self.file)) as db:
            db.execute("ALTER TABLE orders ADD COLUMN note TEXT")
        self.refused(self.file)

    def test_reads_replays_and_failures_do_not_write(self):
        api = self.api
        api("/receive", lot(2), key="first")
        api("/orders", order())
        before = self.file.read_bytes()
        self.snapshot()
        api("/orders/o")
        api("/receive", lot(2), key="first")
        api("/receive", lot(2, expiry=20), 409)
        self.assertEqual(self.file.read_bytes(), before)
        self.stop()
        restarted, _ = self.start()
        self.assertEqual(restarted("/summary")["held"], 1)
        self.assertEqual(self.file.read_bytes(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
