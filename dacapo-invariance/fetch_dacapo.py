#!/usr/bin/env python3
"""Fetch what one DaCapo 23.11-MR2 chopin benchmark needs from the release zip, using HTTP range requests.

The harness jar's META-INF/md5/<bench>.MD5 lists every jar and data file the benchmark checks before
it runs, for all sizes. This fetches those files except the ones over --max-mb or matching --exclude
(inputs of sizes we don't run), then rewrites that list in the harness jar to the files present, so
the stock harness runs with the subset. If the server ignores Range, the zip is downloaded once into
DACAPO_TMPDIR (default: the system temp dir) and deleted afterwards.

usage: fetch_dacapo.py DEST BENCH [--max-mb N] [--exclude GLOB ...] [--list]
DEST receives dacapo-23.11-MR2-chopin.jar and dacapo-23.11-MR2-chopin/{jar,dat}/..., the layout the
harness expects; run it as java -jar DEST/dacapo-23.11-MR2-chopin.jar -s small BENCH.
"""
import argparse
import fnmatch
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
HARNESS = "dacapo-23.11-MR2-chopin.jar"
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
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("dest")
    p.add_argument("bench")
    p.add_argument("--max-mb", type=float, default=300, help="skip files larger than this (default 300)")
    p.add_argument("--exclude", action="append", default=[], help="skip files matching this glob, relative to the data root")
    p.add_argument("--list", action="store_true", help="only print what would be fetched")
    args = p.parse_args()
    try:
        fetch(zipfile.ZipFile(HttpRangeFile(URL)), args)
    except RangeIgnored as e:
        print(f"server ignored the Range header ({e})", file=sys.stderr)
        path = download_whole_zip()
        try:
            fetch(zipfile.ZipFile(path), args)
        finally:
            os.remove(path)


def copy(zf, info, out):
    if os.path.exists(out) and os.path.getsize(out) == info.file_size:
        return
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with zf.open(info) as src, open(out + ".part", "wb") as dst:   # zipfile checks the CRC
        shutil.copyfileobj(src, dst, 4 * 1024 * 1024)
    os.replace(out + ".part", out)


def fetch(zf, args):
    harness = os.path.join(args.dest, HARNESS)
    if not os.path.exists(harness):   # kept afterwards: it holds the lists trimmed for other benchmarks
        copy(zf, zf.getinfo(HARNESS), harness)
    md5_name = f"META-INF/md5/{args.bench}.MD5"
    with zipfile.ZipFile(harness) as hz:
        listed = [(line[:32], line[33:]) for line in hz.read(md5_name).decode().splitlines() if len(line) > 33]
    infos = {i.filename[len(ROOT):]: i for i in zf.infolist() if i.filename.startswith(ROOT) and not i.is_dir()}
    keep, skipped = [], []
    for digest, rel in listed:
        info = infos.get(rel)
        if info is None:
            sys.exit(f"{rel} is listed in {md5_name} but not in the zip")
        if info.file_size > args.max_mb * 1e6 or any(fnmatch.fnmatch(rel, g) for g in args.exclude):
            skipped.append(info)
        else:
            keep.append((digest, rel, info))
    size = lambda infos: sum(i.file_size for i in infos) / 1e6
    print(f"{args.bench}: fetching {len(keep)} files ({size(i for *_, i in keep):.1f} MB), "
          f"skipping {len(skipped)} ({size(skipped):.1f} MB)", file=sys.stderr)
    for i in skipped:
        print(f"  skip {i.file_size / 1e6:9.1f} MB {i.filename[len(ROOT):]}", file=sys.stderr)
    if args.list:
        for _, rel, i in keep:
            print(f"{i.file_size:>12} {rel}")
        return
    for _, rel, i in keep:
        copy(zf, i, os.path.join(args.dest, ROOT, rel))
    trim_md5_list(harness, md5_name, "".join(f"{d} {rel}\n" for d, rel, _ in keep))
    print(f"extracted into {args.dest}", file=sys.stderr)


def trim_md5_list(jar, name, text):
    """Rewrites one entry of the harness jar, keeping every other entry as it is."""
    tmp = jar + ".tmp"
    with zipfile.ZipFile(jar) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for i in src.infolist():
            dst.writestr(i, text if i.filename == name else src.read(i))
    os.replace(tmp, jar)


if __name__ == "__main__":
    main()
