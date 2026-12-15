#!/usr/bin/env python3
"""Extract only what luindex and lusearch need (small/default sizes) from the
DaCapo 23.11-MR2 chopin release zip, using HTTP range requests.

The full release is ~15 GB, mostly inputs for other benchmarks and the
large sizes; this fetches ~115 MB.

usage: fetch-dacapo-subset.py DEST_DIR [--list]
DEST_DIR receives jar/ and dat/ exactly as laid out in the release, plus
the harness jar dacapo-23.11-MR2-chopin.jar.
"""
import io
import os
import shutil
import sys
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


class HttpRangeFile(io.RawIOBase):
    """Seekable read-only view of a remote file; one range request per miss."""

    def __init__(self, url):
        self.url, self.pos, self.buf, self.buf_at = url, 0, b"", 0
        with self._get(0, 0) as r:
            if r.status != 206:
                sys.exit(f"{url}: server ignored the Range header (HTTP {r.status})")
            self.size = int(r.headers["Content-Range"].rsplit("/", 1)[1])

    def _get(self, start, end):
        # The host rejects urllib's default User-Agent with 403.
        req = urllib.request.Request(self.url, headers={
            "Range": f"bytes={start}-{end}", "User-Agent": "dacapo-subset-fetch/1.0"})
        return urllib.request.urlopen(req, timeout=120)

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
            with self._get(self.pos, min(self.pos + want, self.size) - 1) as r:
                self.buf, self.buf_at = r.read(), self.pos
            lo = 0
        data = self.buf[lo:lo + n]
        self.pos += len(data)
        return data


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    dest, list_only = sys.argv[1], "--list" in sys.argv[2:]
    zf = zipfile.ZipFile(HttpRangeFile(URL))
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
