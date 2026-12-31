"""Score every PDF resume in a folder and write the results to a CSV.

Use it to calibrate the ATS score: collect resumes you have judged yourself (strong, average, weak),
run this, and check that the scores put them in the same order. No AI or network calls are made.

    python scripts/score_folder.py path/to/resumes
    python scripts/score_folder.py path/to/resumes --out scores.csv
"""

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.resume_analyzer import analyze_resume  # noqa: E402
from app.services.resume_parser import ResumeError, extract_resume  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, default=Path("resume_scores.csv"))
    args = parser.parse_args()

    files = sorted(args.folder.glob("*.pdf"))
    if not files:
        sys.exit(f"No PDF files in {args.folder}")

    rows = []
    for path in files:
        try:
            text, pages, scanned = extract_resume(path.read_bytes(), max_pages=50)
        except ResumeError as error:
            print(f"  skipped  {path.name}: {error}")
            continue
        result = analyze_resume(text, pages, scanned=scanned)
        row = {"file": path.name, "score": result["ats_score"], "verdict": result["verdict"],
               "pages": pages, "scanned": scanned, "skills": len(result["skills"])}
        for category in result["categories"]:
            row[category["name"]] = f'{category["score"]}/{category["max"]}'
        rows.append(row)
        print(f'  {result["ats_score"]:>3}  {result["verdict"]:<12} {path.name}')

    if not rows:
        sys.exit("No resume could be read.")
    with args.out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    scores = sorted(row["score"] for row in rows)
    print(f"\n{len(rows)} resumes: lowest {scores[0]}, median {scores[len(scores) // 2]}, highest {scores[-1]}")
    print(f"Details written to {args.out}")


if __name__ == "__main__":
    main()
