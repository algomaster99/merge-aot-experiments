#!/usr/bin/env python3
"""Extract only what luindex and lusearch need (small/default sizes) from the
DaCapo 23.11-MR2 chopin release zip, using HTTP range requests.

The full release is ~15 GB unpacked (6.3 GB zip), mostly inputs for other
benchmarks and the large sizes; this fetches ~115 MB. Some Cloudflare edges
answer range requests with the whole file (HTTP 200); then the zip is
downloaded once into DACAPO_TMPDIR (default: the system temp dir), the
subset is extracted, and the zip is deleted.

usage: fetch-dacapo-subset.py DEST_DIR [--list]
DEST_DIR receives jar/ and dat/ exactly as laid out in the release, plus
the harness jar dacapo-23.11-MR2-chopin.jar.
"""
import io
import os
import shutil
import sys
import tempfile
import time
import urllib.request
import zipfile

URL = os.environ.get(
    "DACAPO_ZIP_URL",
    "https://download-r2.dacapobench.org/chopin/dacapo-23.11-MR2-chopin.zip")
ROOT = "dacapo-23.11-MR2-chopin/"
HARNESS = "dacapo-23.11-MR2-chopin.jar"   # top level; lusearch uses its LatencyReporter
WANT = (
    "jar/lib/lucene/",
    "jar/luindex/",
    "jar/lusearch/",
    "dat/luindex/enwiki-anarchism-abydos.md",   # luindex small + default
    "dat/luindex/enwiki-abydos-copleston.md",   # luindex default
    "dat/lusearch/index-default/",              # lusearch small + default
    "dat/lusearch/queries/",
)
CHUNK = 256 * 1024
USER_AGENT = "dacapo-subset-fetch/1.0"   # the host rejects urllib's default with 403


class RangeIgnored(Exception):
    pass


class HttpRangeFile(io.RawIOBase):
    """Seekable read-only view of a remote file; one range request per miss."""

    def __init__(self, url):
        self.url, self.pos, self.buf, self.buf_at = url, 0, b"", 0
        for attempt in range(4):
            with urllib.request.urlopen(self._req(0, 0), timeout=120) as r:
                if r.status == 206:
                    self.size = int(r.headers["Content-Range"].rsplit("/", 1)[1])
                    return
            print(f"range probe got HTTP {r.status}, retrying", file=sys.stderr)
            time.sleep(2 ** attempt)
        raise RangeIgnored(f"HTTP {r.status}")

    def _req(self, start, end):
        return urllib.request.Request(self.url, headers={
            "Range": f"bytes={start}-{end}", "User-Agent": USER_AGENT})

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=io.SEEK_SET):
        self.pos = {io.SEEK_SET: off, io.SEEK_CUR: self.pos + off, io.SEEK_END: self.size + off}[whence]
        return self.pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = min(n, self.size - self.pos)
        if n <= 0:
            return b""
        lo = self.pos - self.buf_at
        if not (0 <= lo and lo + n <= len(self.buf)):
            want = max(n, CHUNK)
            req = self._req(self.pos, min(self.pos + want, self.size) - 1)
            with urllib.request.urlopen(req, timeout=120) as r:
                if r.status != 206:   # never read a full-file body here
                    raise RangeIgnored(f"HTTP {r.status} at offset {self.pos}")
                self.buf, self.buf_at = r.read(), self.pos
            lo = 0
        data = self.buf[lo:lo + n]
        self.pos += len(data)
        return data


def download_whole_zip():
    tmp = tempfile.NamedTemporaryFile(dir=os.environ.get("DACAPO_TMPDIR"), suffix=".zip", delete=False)
    req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
    start, done, step = time.time(), 0, 1 << 30
    with urllib.request.urlopen(req, timeout=120) as r, tmp:
        total = int(r.headers.get("Content-Length", 0))
        print(f"downloading the whole zip ({total / 1e9:.1f} GB) to {tmp.name}", file=sys.stderr)
        while chunk := r.read(16 << 20):
            tmp.write(chunk)
            if (done + len(chunk)) // step > done // step:
                print(f"  {(done + len(chunk)) / 1e9:.0f} GB", file=sys.stderr)
            done += len(chunk)
    if total and done != total:
        os.remove(tmp.name)
        sys.exit(f"download truncated: {done} of {total} bytes")
    print(f"downloaded in {time.time() - start:.0f}s", file=sys.stderr)
    return tmp.name


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        extract(zipfile.ZipFile(HttpRangeFile(URL)), sys.argv[1:])
    except RangeIgnored as e:
        print(f"server ignored the Range header ({e})", file=sys.stderr)
        path = download_whole_zip()
        try:
            extract(zipfile.ZipFile(path), sys.argv[1:])
        finally:
            os.remove(path)


def extract(zf, argv):
    dest, list_only = argv[0], "--list" in argv[1:]
    members = [i for i in zf.infolist()
               if not i.is_dir() and (i.filename == HARNESS or (
                   i.filename.startswith(ROOT) and i.filename[len(ROOT):].startswith(WANT)))]
    if not members:
        sys.exit(f"no matching members under {ROOT} in {URL}")
    total = sum(i.file_size for i in members)
    print(f"{len(members)} files, {total / 1e6:.1f} MB", file=sys.stderr)
    for i in members:
        rel = i.filename[len(ROOT):] if i.filename.startswith(ROOT) else i.filename
        if list_only:
            print(f"{i.file_size:>12} {rel}")
            continue
        out = os.path.join(dest, rel)
        if os.path.exists(out) and os.path.getsize(out) == i.file_size:
            continue
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with zf.open(i) as src, open(out + ".part", "wb") as dst:   # zipfile checks the CRC
            shutil.copyfileobj(src, dst, 4 * 1024 * 1024)
        os.replace(out + ".part", out)
    if not list_only:
        print(f"extracted into {dest}", file=sys.stderr)


if __name__ == "__main__":
    main()
