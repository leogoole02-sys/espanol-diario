#!/usr/bin/env python3
"""Build a Tralive Spanish–Chinese TSV from Tatoeba's detailed sentence and link exports."""
import argparse
from contextlib import contextmanager
import csv
import io
from pathlib import Path
import sqlite3
import tarfile
from tempfile import TemporaryDirectory


@contextmanager
def records(path):
    if not path.name.endswith(".tar.bz2"):
        with path.open(encoding="utf-8", newline="") as stream:
            yield csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
        return
    with tarfile.open(path, "r:bz2") as archive:
        for entry in archive:
            if entry.isfile() and Path(entry.name).suffix == ".csv":
                with io.TextIOWrapper(archive.extractfile(entry), encoding="utf-8", newline="") as stream:
                    yield csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
                return
    raise ValueError(f"No CSV found in {path}")


def load_sentences(db, path):
    def items():
        with records(path) as rows:
            for row in rows:
                if len(row) != 6 or row[1] not in {"spa", "cmn", "zho"}:
                    continue
                text, author = row[2].strip(), row[3].strip()
                if row[0].isdigit() and text and len(text) <= 1800 and author not in {"", "\\N"}:
                    yield int(row[0]), "es" if row[1] == "spa" else "zh", text, author
    db.executemany("INSERT INTO sentence VALUES (?, ?, ?, ?)", items())


def load_links(db, path):
    def items():
        with records(path) as rows:
            for row in rows:
                if len(row) == 2 and all(field.isdigit() for field in row):
                    yield int(row[0]), int(row[1])
    db.executemany("""
        INSERT OR IGNORE INTO pair
        SELECT CASE WHEN a.lang = 'es' THEN a.id ELSE b.id END,
               CASE WHEN a.lang = 'zh' THEN a.id ELSE b.id END
        FROM sentence AS a JOIN sentence AS b ON a.lang <> b.lang
        WHERE a.id = ? AND b.id = ?
        """, items())


def write_index(sentences, links, output):
    with TemporaryDirectory(dir=output.parent) as working:
        db = sqlite3.connect(Path(working) / "sentences.sqlite")
        try:
            db.executescript("""
                CREATE TABLE sentence(id INTEGER PRIMARY KEY, lang TEXT, text TEXT, author TEXT);
                CREATE TABLE pair(es INTEGER, zh INTEGER, PRIMARY KEY(es, zh)) WITHOUT ROWID;
                """)
            load_sentences(db, sentences)
            load_links(db, links)
            db.commit()
            pairs = db.execute("""
                SELECT es.text, zh.text, es.id, zh.id, es.author, zh.author
                FROM pair JOIN sentence AS es ON pair.es = es.id JOIN sentence AS zh ON pair.zh = zh.id
                ORDER BY es.id, zh.id
                """)
            staged = Path(working) / "phrases.tsv"
            with staged.open("w", encoding="utf-8", newline="") as stream:
                stream.write("# Tatoeba Spanish–Chinese pairs, CC BY 2.0 FR: https://creativecommons.org/licenses/by/2.0/fr/\n")
                stream.write("# Source: https://tatoeba.org. Source sentences were paired and filtered by language.\n")
                count = 0
                for spanish, chinese, es_id, zh_id, es_author, zh_author in pairs:
                    stream.write(f"# Attribution for the next pair: {es_author} https://tatoeba.org/en/sentences/show/{es_id} ; "
                                 f"{zh_author} https://tatoeba.org/en/sentences/show/{zh_id}\n")
                    stream.write(f"{spanish}\t{chinese}\t{es_id}\t{zh_id}\n")
                    count += 1
            if not count:
                raise ValueError("The files contain no attributed Spanish–Chinese sentence pairs")
            staged.replace(output)
            return count
        finally:
            db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sentences", type=Path, required=True, help="Official Tatoeba detailed sentence export")
    parser.add_argument("--links", type=Path, required=True, help="Official Tatoeba link export")
    parser.add_argument("--output", type=Path, default=Path("tatoeba-es-zh.tsv"))
    args = parser.parse_args()
    count = write_index(args.sentences, args.links, args.output)
    print(f"Wrote {count} directly linked sentence pairs to {args.output}")


if __name__ == "__main__":
    main()
