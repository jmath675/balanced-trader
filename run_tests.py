"""Run every offline unit test in the repo: py run_tests.py  (or python3 run_tests.py)

Each skills/<name>/scripts folder is its own test suite (the scripts import their neighbours by
folder), so each one runs in its own process. Exit code 1 if any suite fails.
"""
import glob, os, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def main():
    failed = []
    for d in sorted(glob.glob(os.path.join(ROOT, "skills", "*", "scripts"))):
        if not glob.glob(os.path.join(d, "test_*.py")):
            continue
        name = os.path.relpath(d, ROOT)
        print("==", name, flush=True)
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", d] + sys.argv[1:], cwd=ROOT)
        if r.returncode:
            failed.append(name)
    print("FAILED: " + ", ".join(failed) if failed else "all suites passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
