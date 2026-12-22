# Dune Saga Dictionary

Originally from https://github.com/dj-louw/dune-dict

Added steps to create a dictionary for Kobo ereaders.

---

A lookup dictionary for the in-universe words of Frank Herbert's Dune saga, books 1 to 6.
It covers Fremen and Imperium vocabulary, factions, planets, technology, and characters.

Load it on an e-reader and tap a word such as *melange*, *sietch*, or *ghola*. You get a
short answer without leaving the page.

The six books are:

1. Dune
2. Dune Messiah
3. Children of Dune
4. God Emperor of Dune
5. Heretics of Dune
6. Chapterhouse: Dune

## The source file

`dune-dict.txt` is the only source of truth and is used to build the actual dictionary file that is used on e-readers.

```
term<TAB>description
```

Edit this file directly. Everything else here is generated from it.

The build enforces these rules and stops on any break, with the line number:

- Exactly one tab per line. The term is before it, the description after it.
- One line per entry. A description never contains a tab or a line break.
- No empty term and no empty definition.
- Terms are unique, ignoring case.
- No null byte, and no term longer than 255 bytes.
- Encoding is UTF-8. Lines end with a single newline.

Lines are sorted by term, case-insensitive. A file that is out of order gives a warning,
not an error. The output is sorted either way.

## What is in it

- 287 entries from Terminology of the Imperium, the glossary printed in *Dune*.
- ~200 terms and concepts from books 2 to 6.
- ~150 characters.
- ~70 minor terms, objects, and short names.
- ~15 entries from Cartographic Notes, the place list printed in *Dune*.

Books 2 to 6 have no glossary of their own. Those entries were written from the text
of the books. Every added term was traced to a real passage before it was described.
No term was included unless it appears in one of the six books.

## Building the StarDict release

The built dictionary is not stored in this repository. It is published as a release
asset. To build it, you need Python 3.8 or later and nothing else.

Run this from the repository root:

```bash
python scripts/make_stardict.py --version 1.0.0
```

The script writes four things into `dist/`:

- `dune-dict/dune-dict.ifo`, the dictionary header.
- `dune-dict/dune-dict.idx`, the sorted word index.
- `dune-dict/dune-dict.dict.dz`, the definitions, dictzip compressed.
- `dune-dict-1.0.0.tar.gz`, the archive to attach to a GitHub release.

### Options

- `--check-only` reads the source file and writes nothing. Use it in a pull request.
- `--version X.Y.Z` sets the version in the archive name and the header.
- `--no-compress` writes a plain `.dict` instead of `.dict.dz`.
- `--no-archive` skips the `.tar.gz` file.
- `--source PATH` and `--out PATH` move the input and the output.

### What the script proves

The script reads its own index back before it finishes. It makes sure that:

- The index holds one word for every source entry.
- Each offset and length in the index returns the right definition.
- The index is in the byte order that StarDict binary search needs.

That order is unusual. StarDict compares two words with an ASCII case-insensitive test
first. If the two are equal, it compares the raw bytes. If the index is sorted any other
way, a reader cannot find the word.

### Notes on the format

A StarDict dictionary is three files that share a base name. The `.idx` file holds the
words, each followed by a 32-bit offset and a 32-bit length, both big-endian. Those point
into the `.dict` file, which is the definitions joined end to end.

`sametypesequence=m` in the header declares every definition as plain UTF-8 text. The
reader then needs no type byte in front of each definition.

The `.dz` file is a gzip file with one extra field. That field lists the compressed size
of each 58315-byte block. A reader can seek to one definition without inflating the whole
file. Any gzip tool can still read the file.

## Installing on a reader

KOReader, GoldenDict, and StarDict all read this format.

For KOReader, copy the `dune-dict` folder into `koreader/data/dict/` on the device.
Then restart KOReader.

For Crossink-based e-readers (such as the XTEink series), first run the dictionary through [Inky](https://inky.crossink.dev/#dictionary-tools) to optimise it, then upload to the `dictionaries` on your SD card. More info [here](https://crossink.dev/dictionary.html).

## Sources and copyright

The ~300 glossary entries and the 13 cartographic entries are taken from the appendices
of *Dune*. That text is the work of Frank Herbert and the rights belong to his estate
and his publishers. The remaining 420 entries are original descriptions written from the
books.

This is an unofficial fan reference. It is not endorsed by the rights holders. Check
your own position before you publish or redistribute it.

--- 

# Addendum for Kobo

## Instructions for building a Kobo dictionary.

1. Create a python virtual environment and "activate" it.

refer to: [python standard library](https://docs.python.org/3/library/venv.html)


```
python3 -m venv /path/to/virtual/environment
```

I chose:

```
python3 -m venv ~/.venv/kobo
. ~/.venv/kobo/bin/activate
```

2. Install  pyglossary marisa-trie

```
pip install pyglossary marisa-trie
```

The following are contained in the ./scripts/kobo.sh

3. Tag the dictionary file

```
awk -F'\t' 'BEGIN{OFS="\t"} {print $1, $2 "<p><i>Dune glossary</i></p>"}' dune-dict.txt > dist/dune-tagged.txt
```

4. Create the dictionary

```
pyglossary dune-tagged.txt dist/dicthtml-du.zip --read-format=Tabfile --write-format=Kobo
```

5. Copy `dist/dicthtml-du.zip` to `.kobo/custom-dict` on your Kobo device. 

Unfortunately, due to how the Kobo will use the dictionary, it will show up in your menu list of dictionaries as "dicthtml-du.zip"
