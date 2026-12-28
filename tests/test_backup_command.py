from pathlib import Path
from route_fixtures import SeededRouteCase
from database import get_connection
class BackupCommandTests(SeededRouteCase):
    def test_cli_creates_snapshot_and_rejects_reuse(self):
        target=Path(self.directory.name)/"backup.sqlite"
        runner=self.app.test_cli_runner()
        result=runner.invoke(args=["backup-db",str(target)])
        self.assertEqual(result.exit_code,0,result.output)
        self.assertTrue(target.exists())
        copied=get_connection(target)
        try:
            self.assertEqual(copied.execute("SELECT COUNT(*) FROM students").fetchone()[0],2)
        finally:
            copied.close()
        duplicate=runner.invoke(args=["backup-db",str(target)])
        self.assertNotEqual(duplicate.exit_code,0)

    def test_cli_reports_missing_backup_directory(self):
        target = Path(self.directory.name) / "missing" / "backup.sqlite"
        runner = self.app.test_cli_runner()

        result = runner.invoke(args=["backup-db", str(target)])

        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("Backup directory does not exist.", result.output)
        self.assertFalse(target.exists())

