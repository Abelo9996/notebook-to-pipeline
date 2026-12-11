from __future__ import annotations

import json
import shlex

import anyio

from notebook_to_pipeline.cli import main


def test_cli_analyze_json(nb_factory, capsys):
    nb = nb_factory(["y = x + 1", "x = 1"])
    code = main(["analyze", str(nb), "--json", "--strict"])
    out = json.loads(capsys.readouterr().out)
    assert code == 1
    assert out["summary"]["predicts_top_to_bottom_failure"] is True


def test_cli_analyze_text(nb_factory, capsys):
    nb = nb_factory(["import pandas as pd", "df = pd.read_csv('a.csv')"])
    assert main(["analyze", str(nb)]) == 0
    text = capsys.readouterr().out
    assert "Proposed stages" in text and "load.py" in text and "Next:" in text


def test_cli_missing_file(capsys, tmp_path):
    assert main(["analyze", str(tmp_path / "nope.ipynb")]) == 2


def test_mcp_server_lists_tools():
    from notebook_to_pipeline.mcp_server import build_server

    server = build_server()

    async def names():
        tools = await server.list_tools()
        return sorted(t.name for t in tools)

    assert anyio.run(names) == [
        "analyze_notebook",
        "capture_reference",
        "pipeline",
        "scaffold_pipeline",
        "verify_pipeline",
        "write_report",
    ]


def test_cli_setup_json_is_valid_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path))  # no agent CLIs on PATH
    (tmp_path / ".cursor").mkdir()
    assert main(["setup", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["dry_run"] is True
    assert any("Cursor" in a["description"] for a in out["actions"])


def test_mcp_pipeline_is_compact():
    from notebook_to_pipeline.mcp_server import _compact_pipeline

    r = {
        "verdict": "equivalent",
        "locked": 12,
        "findings": [
            {
                "category": "hidden state",
                "severity": "info",
                "kind": "x",
                "message": "m",
                "cells": [],
            }
        ],
        "out": "/tmp/p",
        "package": "p",
        "pipeline_spec": "src/p/pipeline.py:run",
        "test_file": "tests/test_equivalence.py",
        "scaffold": {"test_command": "uv run pytest -q"},
        "report_md": "/tmp/p/report.md",
        "card": {"png": "/tmp/p/card.png"},
    }
    out = _compact_pipeline(r)
    assert out["verdict"] == "equivalent" and out["locked"] == 12
    assert out["test_command"] == "uv run pytest -q"
    assert out["findings"][0]["category"] == "hidden state"
    assert out["next_steps"]


def test_mcp_analyze_is_compact(nb_factory):
    from notebook_to_pipeline.analysis import analyze
    from notebook_to_pipeline.mcp_server import _compact_analysis

    nb = nb_factory(["import pandas as pd", "df = pd.read_csv('a.csv')", "n = len(df)"])
    out = _compact_analysis(analyze(nb))
    assert "cells" not in out and "edges" not in out
    assert out["suggested_artifacts"] == ["df", "n"]
    assert out["next_steps"] and "capture_reference" in out["next_steps"][0]


def test_analyze_quotes_capture_command_for_notebook_with_spaces(nb_factory, capsys, monkeypatch):
    original = nb_factory(["answer = 42"])
    notebook = original.rename(original.with_name("My Analysis.ipynb"))
    monkeypatch.chdir(notebook.parent)
    assert main(["analyze", notebook.name]) == 0
    suggestion = capsys.readouterr().out.split("record the reference: `")[1].split("`")[0]
    assert shlex.split(suggestion) == ["nb2p", "capture", notebook.name]


def test_analyze_capture_keeps_the_home_prefix_expandable(
    nb_factory, capsys, monkeypatch, tmp_path
):
    original = nb_factory(["answer = 42"])
    home = tmp_path / "home"
    home.mkdir()
    notebook = original.rename(home / "My Analysis.ipynb")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(elsewhere)
    assert main(["analyze", str(notebook)]) == 0
    assert "nb2p capture ~/'My Analysis.ipynb'" in capsys.readouterr().out


def test_cli_verify_rejects_empty_rename_before_running(tmp_path, capsys):
    for value in ("missing_equals", "=replacement", "original=  "):
        code = main(
            [
                "verify",
                "--reference",
                str(tmp_path / "missing"),
                "--pipeline",
                "missing.py",
                "--rename",
                value,
            ]
        )
        assert code == 2
        assert "--rename expects REFERENCE_NAME=PIPELINE_NAME" in capsys.readouterr().err


def test_cli_verify_rejects_conflicting_renames_before_running(tmp_path, capsys):
    code = main(
        [
            "verify",
            "--reference",
            str(tmp_path / "missing"),
            "--pipeline",
            "missing.py",
            "--rename",
            "result=table",
            "--rename",
            "result=chart",
        ]
    )
    assert code == 2
    assert "--rename maps 'result' to more than one pipeline artifact" in capsys.readouterr().err


def test_cli_verify_rejects_nonfinite_or_negative_tolerances(tmp_path, capsys):
    import pytest

    for flag, value in (("--rtol", "inf"), ("--atol", "nan"), ("--atol", "-0.25")):
        with pytest.raises(SystemExit) as error:
            main(["verify", "--reference", str(tmp_path), "--pipeline", "missing.py", flag, value])
        assert error.value.code == 2
        assert "expected a finite, nonnegative tolerance" in capsys.readouterr().err
