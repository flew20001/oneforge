"""Replay published snapshots. Run only if you trust the included source."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

base = Path(__file__).resolve().parent
success = True
for artifact in sorted((base / "runs").glob("*.py")):
    csv = artifact.name.startswith("merge-")
    with TemporaryDirectory() as folder:
        shutil.copyfile(artifact, Path(folder) / ("merge.py" if csv else "rooms.py"))
        for name in (["orders"] if csv else ["rooms","storage"]):
            result = subprocess.run([sys.executable, str(base/f"{name}.py"), folder],
                                    capture_output=True,text=True,timeout=90)
            if result.returncode not in (0,1) or not result.stdout:
                sys.exit(result.stderr or "Harness stopped")
            actual = json.loads(result.stdout)
            suffix = "-storage" if name == "storage" else ""
            expected = json.loads(artifact.with_name(artifact.stem+suffix+".json").read_text())
            match = expected == actual
            success &= match
            print(f"{artifact.stem:<12} {name:<9} {actual['passed']}/{actual['total']}",
                  "reproduced" if match else "DIFFERS")
sys.exit(int(not success))
