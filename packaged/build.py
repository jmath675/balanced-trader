"""Rebuild packaged/<skill>.skill from skills/<skill>/ (every skill folder that has a SKILL.md).

    py packaged/build.py

The zips are deterministic (fixed timestamps, sorted entries), so rebuilding unchanged sources gives identical files.
"""
import glob, os, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAMP = (2026, 1, 1, 0, 0, 0)


def build(skill_dir, out):
    name = os.path.basename(skill_dir)
    files = []
    for d, dirs, fs in os.walk(skill_dir):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        files += [os.path.join(d, f) for f in fs if not f.endswith(".pyc")]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(files):
            info = zipfile.ZipInfo(name + "/" + os.path.relpath(f, skill_dir).replace(os.sep, "/"), STAMP)
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, open(f, "rb").read())
    return len(files)


def main():
    for skill in sorted(glob.glob(os.path.join(ROOT, "skills", "*", "SKILL.md"))):
        d = os.path.dirname(skill)
        out = os.path.join(ROOT, "packaged", os.path.basename(d) + ".skill")
        print("%-28s %3d files" % (os.path.relpath(out, ROOT), build(d, out)))


if __name__ == "__main__":
    main()
