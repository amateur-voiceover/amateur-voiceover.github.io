"""One-off: overwrite cover.jpg on IA items with approved real book covers in this folder."""
import os, sys, glob, time
import internetarchive as ia

ak, sk = os.environ.get("IA_ACCESS_KEY"), os.environ.get("IA_SECRET_KEY")
if not ak or not sk:
    sys.exit("IA_ACCESS_KEY / IA_SECRET_KEY are not set")
s = ia.get_session(config={"s3": {"access": ak, "secret": sk}})
failed = []
for path in sorted(glob.glob(os.path.join(os.path.dirname(__file__), "dv-*.jpg"))):
    ident = os.path.basename(path)[:-4]
    try:
        r = s.get_item(ident).upload({"cover.jpg": path}, retries=5, retries_sleep=20)
        print(ident, [x.status_code for x in r])
        if not all(x.status_code == 200 for x in r):
            failed.append(ident)
    except Exception as e:
        failed.append(ident); print("FAILED", ident, repr(e)[:200])
    time.sleep(2)
sys.exit(1 if failed else 0)
