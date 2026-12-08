"""Write the three-hour Priya variant beside the canonical fixture. No backend credentials needed."""

import json
from pathlib import Path


def main():
    data_dir = Path(__file__).resolve().parents[1] / "data"
    roster = json.loads((data_dir / "developers.json").read_text(encoding="utf-8"))
    priya = next(p for p in roster["developers"] if p["id"] == "dev-priya")
    for entry, hours in zip(
        sorted(priya["capacity"], key=lambda e: e["date"]), [1, 0, 1, 0, 1], strict=True
    ):
        entry["net_hours"] = hours
    output = data_dir / "developers.priya-three-hours.json"
    output.write_text(json.dumps(roster, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output.name}. Priya has three net hours across the five demo days.")


if __name__ == "__main__":
    main()
