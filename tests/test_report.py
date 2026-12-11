import json
from pathlib import Path

from notebook_to_pipeline.report import build_report, render_markdown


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


def test_report_shows_the_captured_platform_without_guessing():
    import platform
    import sys

    from notebook_to_pipeline.execution import python_info

    reference = (
        Path(__file__).resolve().parents[1]
        / "examples"
        / "pandas-cookbook-snowiest-month"
        / "evidence"
        / "report.json"
    )
    report = json.loads(reference.read_text())
    assert "Kernel platform:" not in render_markdown(report)
    report["reference"]["python"] = python_info(sys.executable)
    assert f"Kernel platform: {platform.system()} ({platform.machine()})" in render_markdown(report)


def test_report_accepts_legacy_capture_with_null_difference(tmp_path):
    reference = (
        Path(__file__).resolve().parents[1]
        / "examples"
        / "pandas-cookbook-snowiest-month"
        / "evidence"
        / "reference"
    )
    cap = json.loads((reference / "capture.json").read_text())
    cap["execution"]["cells"] = [
        {"label": "cell 1", "saved_output": "different", "first_difference": None}
    ]
    cap["execution"]["saved_outputs"] = {"same": 0, "different": 1, "none": 0}
    (tmp_path / "capture.json").write_text(json.dumps(cap))
    (tmp_path / "analysis.json").write_bytes((reference / "analysis.json").read_bytes())

    report = build_report(tmp_path, out=tmp_path / "report")

    assert report["reference"]["saved_output_differences"] == [{"cell": "cell 1"}]
    assert "1 different" in Path(report["report_md"]).read_text()
