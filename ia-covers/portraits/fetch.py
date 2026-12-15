"""Download the public-domain author portraits listed in pick.json from Wikimedia Commons."""
import json, os, time, urllib.parse, urllib.request
UA = {"User-Agent": "DilettanteVoiceoverCovers/0.1 (https://amateur-voiceover.github.io/)"}
here = os.path.dirname(__file__)
pick = json.load(open(os.path.join(here, "pick.json")))
files = sorted(set(pick.values()))
u = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(
    dict(action="query", titles="|".join(files), prop="imageinfo", iiprop="url|extmetadata", iiurlwidth=900, format="json"))
pages = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60))["query"]["pages"]
meta = {}
for pg in pages.values():
    ii = pg["imageinfo"][0]
    url = ii.get("thumburl") or ii["url"]
    if "thumb.wikimedia.org" in url:
        url = url.replace("thumb.wikimedia.org", "upload.wikimedia.org")
    name = pg["title"][5:]
    out = os.path.join(here, urllib.parse.quote(name, safe="") + ".img")
    data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
    open(out, "wb").write(data)
    meta[pg["title"]] = dict(local=os.path.basename(out), license=ii["extmetadata"].get("LicenseShortName", {}).get("value"), page=ii["descriptionurl"])
    print(pg["title"], len(data), meta[pg["title"]]["license"])
    time.sleep(3)
json.dump(meta, open(os.path.join(here, "meta.json"), "w"), ensure_ascii=False, indent=1)
