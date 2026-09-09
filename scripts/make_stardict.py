#!/usr/bin/env python3
"""Convert dune-dict.txt into a StarDict dictionary.

Reads the tab-separated source file, checks it, and writes a StarDict set
(.ifo, .idx, .dict.dz) plus a .tar.gz for a GitHub release.

Needs Python 3.8 or later. No third-party packages.

    python scripts/make_stardict.py
    python scripts/make_stardict.py --check-only
    python scripts/make_stardict.py --version 1.1.0 --no-compress
"""

import argparse
import datetime
import os
import pathlib
import re
import struct
import sys
import tarfile
import zlib

REPO = pathlib.Path(__file__).resolve().parent.parent
SOURCE = REPO / "dune-dict.txt"
DIST = REPO / "dist"

BASENAME = "dune-dict"
BOOKNAME = "Dune Saga Dictionary"
AUTHOR = "dune-dict contributors"
DESCRIPTION = (
    "In-universe words, names and places of Frank Herbert's Dune saga, books 1-6. "
    "Unofficial fan reference."
)

# StarDict limits
MAX_WORD_BYTES = 255
# dictzip uncompressed chunk size, as used by the dictzip tool itself
DICTZIP_CHUNK = 58315


# --------------------------------------------------------------------------- read

def read_source(path):
    """Return a list of (term, definition). Exits with a report if the file is bad."""
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        sys.exit("error: source file not found: %s" % path)
    except UnicodeDecodeError as exc:
        sys.exit("error: %s is not valid UTF-8 (%s)" % (path, exc))

    if "\r" in raw:
        print("warning: source contains carriage returns; they are stripped")

    entries = []
    errors = []
    seen = {}

    for number, line in enumerate(raw.split("\n"), start=1):
        line = line.rstrip("\r")
        if not line.strip():
            continue
        if line.count("\t") != 1:
            errors.append("line %d: expected exactly one tab, found %d"
                          % (number, line.count("\t")))
            continue
        term, definition = line.split("\t")
        term = term.strip()
        definition = definition.strip()
        if not term:
            errors.append("line %d: empty term" % number)
            continue
        if not definition:
            errors.append("line %d: empty definition for %r" % (number, term))
            continue
        if "\0" in term or "\0" in definition:
            errors.append("line %d: null byte in entry %r" % (number, term))
            continue
        term_bytes = len(term.encode("utf-8"))
        if term_bytes > MAX_WORD_BYTES:
            errors.append("line %d: term is %d bytes, the StarDict limit is %d"
                          % (number, term_bytes, MAX_WORD_BYTES))
            continue
        key = term.lower()
        if key in seen:
            errors.append("line %d: duplicate term %r, first seen on line %d"
                          % (number, term, seen[key]))
            continue
        seen[key] = number
        entries.append((term, definition))

    if errors:
        for message in errors:
            print("error: %s" % message, file=sys.stderr)
        sys.exit("stopped: %d problem(s) in %s" % (len(errors), path.name))

    if not entries:
        sys.exit("error: no entries found in %s" % path.name)

    return entries


def check_sorted(entries):
    """Report if the source file is out of order. Does not stop the build."""
    terms = [term for term, _ in entries]
    if terms != sorted(terms, key=lambda t: (t.lower(), t)):
        print("warning: source file is not sorted by term; the output is sorted anyway")


# ------------------------------------------------------------------------- format

def index_sort_key(term):
    """Order the index the way StarDict compares words.

    StarDict compares words with an ASCII case-insensitive test first, then falls
    back to a plain byte comparison. Its binary search fails if the order differs.
    """
    data = term.encode("utf-8")
    folded = bytes(b - 32 if 97 <= b <= 122 else b for b in data)
    return (folded, data)


def build_idx_and_dict(entries):
    """Return (idx_bytes, dict_bytes) for the given entries."""
    body = bytearray()
    index = bytearray()
    for term, definition in sorted(entries, key=lambda e: index_sort_key(e[0])):
        data = definition.encode("utf-8")
        index += term.encode("utf-8") + b"\0"
        index += struct.pack(">II", len(body), len(data))
        body += data
    return bytes(index), bytes(body)


def dictzip(data, filename, mtime):
    """Compress data as a dictzip file: gzip plus a random-access extra field.

    StarDict and KOReader both read .dict.dz. The chunk table lets a reader seek
    to one definition without inflating the whole file.
    """
    chunks = [data[i:i + DICTZIP_CHUNK]
              for i in range(0, len(data), DICTZIP_CHUNK)] or [b""]
    if len(chunks) > 32764:
        raise ValueError("too many chunks for a dictzip extra field")

    compressor = zlib.compressobj(9, zlib.DEFLATED, -zlib.MAX_WBITS)
    pieces = []
    for chunk in chunks:
        piece = compressor.compress(chunk) + compressor.flush(zlib.Z_FULL_FLUSH)
        if len(piece) > 0xFFFF:
            raise ValueError("compressed chunk does not fit in two bytes")
        pieces.append(piece)
    pieces[-1] += compressor.flush(zlib.Z_FINISH)

    # 'RA' subfield: version, chunk length, chunk count, then one length per chunk
    subfield = struct.pack("<HHH", 1, DICTZIP_CHUNK, len(chunks))
    subfield += b"".join(struct.pack("<H", len(p)) for p in pieces)
    extra = b"RA" + struct.pack("<H", len(subfield)) + subfield

    name = filename.encode("utf-8") + b"\0"
    header = struct.pack("<BBBBIBB", 0x1F, 0x8B, 8, 0x04 | 0x08,
                         int(mtime), 2, 3)
    header += struct.pack("<H", len(extra)) + extra + name

    trailer = struct.pack("<II", zlib.crc32(data) & 0xFFFFFFFF,
                          len(data) & 0xFFFFFFFF)
    return header + b"".join(pieces) + trailer


def build_ifo(entries, idx_size, version):
    """Return the .ifo text. 'version' below is the StarDict format version, fixed at 3.0.0."""
    today = datetime.date.today().isoformat()
    lines = [
        "StarDict's dict ifo file",
        "version=3.0.0",
        "bookname=%s" % BOOKNAME,
        "wordcount=%d" % len(entries),
        "idxfilesize=%d" % idx_size,
        "sametypesequence=m",
        "author=%s" % AUTHOR,
        "description=%s (release %s)" % (DESCRIPTION, version),
        "date=%s" % today,
    ]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------- verify

def verify(idx_bytes, dict_bytes, entries):
    """Read the generated files back and confirm every entry looks up correctly."""
    parsed = []
    position = 0
    while position < len(idx_bytes):
        end = idx_bytes.index(b"\0", position)
        term = idx_bytes[position:end].decode("utf-8")
        offset, size = struct.unpack(">II", idx_bytes[end + 1:end + 9])
        parsed.append((term, offset, size))
        position = end + 9

    if len(parsed) != len(entries):
        raise AssertionError("index holds %d words, source holds %d"
                             % (len(parsed), len(entries)))

    expected = {term: definition for term, definition in entries}
    for term, offset, size in parsed:
        got = dict_bytes[offset:offset + size].decode("utf-8")
        if got != expected[term]:
            raise AssertionError("definition mismatch for %r" % term)

    keys = [index_sort_key(term) for term, _, _ in parsed]
    if keys != sorted(keys):
        raise AssertionError("index is not in StarDict order")

    return len(parsed)


# --------------------------------------------------------------------------- main

def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=pathlib.Path, default=SOURCE,
                        help="tab-separated source file (default: dune-dict.txt)")
    parser.add_argument("--out", type=pathlib.Path, default=DIST,
                        help="output directory (default: dist)")
    parser.add_argument("--version", default="0.0.0-dev",
                        help="release version, used in the archive name")
    parser.add_argument("--no-compress", action="store_true",
                        help="write a plain .dict instead of .dict.dz")
    parser.add_argument("--no-archive", action="store_true",
                        help="skip the .tar.gz release archive")
    parser.add_argument("--check-only", action="store_true",
                        help="check the source file and write nothing")
    args = parser.parse_args()

    entries = read_source(args.source)
    check_sorted(entries)
    print("read %d entries from %s" % (len(entries), args.source.name))

    if args.check_only:
        print("source file is valid")
        return 0

    idx_bytes, dict_bytes = build_idx_and_dict(entries)
    checked = verify(idx_bytes, dict_bytes, entries)
    print("verified %d entries against the generated index" % checked)

    target = args.out / BASENAME
    target.mkdir(parents=True, exist_ok=True)

    (target / (BASENAME + ".ifo")).write_text(
        build_ifo(entries, len(idx_bytes), args.version), encoding="utf-8")
    (target / (BASENAME + ".idx")).write_bytes(idx_bytes)

    for stale in (BASENAME + ".dict", BASENAME + ".dict.dz"):
        if (target / stale).exists():
            (target / stale).unlink()

    if args.no_compress:
        dict_name = BASENAME + ".dict"
        (target / dict_name).write_bytes(dict_bytes)
    else:
        dict_name = BASENAME + ".dict.dz"
        mtime = args.source.stat().st_mtime
        (target / dict_name).write_bytes(
            dictzip(dict_bytes, BASENAME + ".dict", mtime))

    for name in (BASENAME + ".ifo", BASENAME + ".idx", dict_name):
        size = (target / name).stat().st_size
        print("  %-22s %8d bytes" % (name, size))

    if not args.no_archive:
        archive = args.out / ("%s-%s.tar.gz" % (BASENAME, args.version))
        with tarfile.open(archive, "w:gz") as tar:
            for name in sorted(os.listdir(target)):
                tar.add(target / name, arcname="%s/%s" % (BASENAME, name))
        print("packaged %s (%d bytes)" % (archive.name, archive.stat().st_size))

    print("done: %s" % target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
