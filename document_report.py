"""Report the number of documents and total characters per owner."""

import sys
from pathlib import Path

import pandas as pd

from loader import load_documents


def build_owner_report(records: list[dict]) -> pd.DataFrame:
    """Group document records by owner, counting documents and summing char_count."""
    if not records:
        return pd.DataFrame(columns=["owner", "documents", "total_chars"])
    frame = pd.DataFrame(records)
    report = (
        frame.groupby("owner", dropna=False)
        .agg(documents=("source_file", "count"), total_chars=("char_count", "sum"))
        .reset_index()
        .sort_values("owner")
    )
    return report


def main() -> None:
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/policies")
    if not directory.is_dir():
        sys.exit(f"Directory not found: {directory}")
    report = build_owner_report(load_documents(directory))
    print(report.to_string(index=False))


if __name__ == "__main__":
    main()
