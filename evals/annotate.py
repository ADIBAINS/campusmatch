"""Resume a human review of a blinded pool and save each grade atomically."""

from argparse import ArgumentParser
import csv
from pathlib import Path
from tempfile import NamedTemporaryFile


def save(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", newline="", dir=path.parent, delete=False
    ) as handle:
        temp = Path(handle.name)
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def annotate(pool, output):
    with pool.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)
    if output.exists():
        with output.open(newline="") as handle:
            existing = list(csv.DictReader(handle))
        # Never carry a grade over to changed filters or changed employer text.
        identity = [name for name in fields if name not in {"grade", "notes"}]
        saved = {tuple(row[k] for k in identity): row for row in existing}
        if saved.keys() != {tuple(row[k] for k in identity) for row in rows}:
            raise ValueError("Review pool changed. Choose a new output path.")
        for row in rows:
            old = saved[tuple(row[k] for k in identity)]
            row.update(grade=old["grade"], notes=old["notes"])
    else:
        save(output, fields, rows)
    for row in rows:
        if row["grade"]:
            continue
        print(
            f"\n{row['split']} · {row['query']}\n{row['filters']}\n{row['title']} · {row['company']}\n{row['employer_text']}"
        )
        while True:
            grade = input("Grade 0/1/2, Enter to skip, or q to finish: ").strip()
            if grade == "q":
                return
            if grade in {"", "0", "1", "2"}:
                break
        if grade:
            row["grade"] = grade
            save(output, fields, rows)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("pool", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    annotate(args.pool, args.output)
