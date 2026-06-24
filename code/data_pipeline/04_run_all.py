import subprocess
import sys
from pathlib import Path


CODE_DIR = Path(__file__).resolve().parent


def run(script: str):
    cmd = [sys.executable, str(CODE_DIR / script)]
    print("RUN", " ".join(cmd))
    subprocess.check_call(cmd)


def main():
    run("01_clean_scf.py")
    run("02_clean_greenwashing.py")
    run("03_build_panel.py")


if __name__ == "__main__":
    main()

