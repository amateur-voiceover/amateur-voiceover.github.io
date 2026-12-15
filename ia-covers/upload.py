"""One-off: upload generated covers to their Internet Archive items as cover.jpg."""
import os, sys, glob, time
import internetarchive as ia

ak, sk = os.environ.get("IA_ACCESS_KEY"), os.environ.get("IA_SECRET_KEY")
if not ak or not sk:
    sys.exit("IA_ACCESS_KEY / IA_SECRET_KEY are not set")
s = ia.get_session(config={"s3": {"access": ak, "secret": sk}})
ok, skipped, failed = [], [], []
for path in sorted(glob.glob(os.path.join(os.path.dirname(__file__), "dv-*.jpg"))):
    ident = os.path.basename(path)[:-4]
    item = s.get_item(ident)
    if not item.exists:
        failed.append((ident, "item not found")); continue
    if item.get_file("cover.jpg").exists:
        skipped.append(ident); continue
    try:
        r = item.upload({"cover.jpg": path}, retries=5, retries_sleep=20, verbose=False)
        if all(x.status_code == 200 for x in r):
            ok.append(ident)
        else:
            failed.append((ident, [x.status_code for x in r]))
    except Exception as e:
        failed.append((ident, repr(e)[:200]))
    time.sleep(2)
print(f"uploaded {len(ok)}, already there {len(skipped)}, failed {len(failed)}")
for f in failed: print("FAILED", *f)
sys.exit(1 if failed else 0)
