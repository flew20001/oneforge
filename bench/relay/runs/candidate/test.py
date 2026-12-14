"""Run the complete black-box suite with the active Python interpreter."""
from pathlib import Path
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parent
    checks = ("guard", "orders", "delivery", "race", "storage", "model")
    for name in checks:
        subprocess.run([sys.executable, "-B", f"checks/{name}.py"], cwd=root,
                       check=True, timeout=120)
    print(f"{len(checks)} suites passed")


if __name__ == "__main__":
    main()
