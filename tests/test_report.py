import json
from pathlib import Path

from notebook_to_pipeline.report import render_markdown


def test_recorded_verification_leads_with_changed_artifacts():
    evidence = (
        Path(__file__).resolve().parents[1]
        / "examples"
        / "pandas-cookbook-snowiest-month"
        / "evidence"
    )
    report = json.loads((evidence / "report.json").read_text())
    difference = json.loads((evidence / "caught-mistake" / "verify.json").read_text())
    report["verdict"] = difference["verdict"]
    report["verification"] = difference
    markdown = render_markdown(report)
    table = markdown.split("| Artifact | Kind | Result | Detail |\n", 1)[1].split("\n\n", 1)[0]
    assert table.index("| `temperature` |") < table.index("| `weather_2012` |")
    assert "first difference at temperature.index[0]" in table
    assert report["verification"]["artifacts"][0]["name"] == "weather_2012"
