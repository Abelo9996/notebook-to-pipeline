# Notebook verification reference

[Back to the README](../README.md)

## Use it with your agent

```
uvx notebook-to-pipeline setup --yes
```

Restart Claude Code (or Codex, or Cursor), open the folder with your notebook and ask:

> Can you turn snowiest_month.ipynb into a proper Python pipeline (a small package with a test) and
> prove the outputs didn't change? Keep it small.

From a real headless Claude Code session on the pandas-cookbook notebook in
[examples/](../examples/README.md), with only this tool's MCP server (a local build of 0.1.1) and skill loaded. The agent called
`analyze_notebook`, `capture_reference`, wrote `src/snowiest_month/pipeline.py`, called
`verify_pipeline` and `write_report`, and finished with:

> I turned the notebook into a small package with tests, and the outputs didn't change. The
> verification tool says **equivalent**: all 11 compared outputs match. That's 6 variables
> (dataframes and series), each identical byte for byte, and 5 figures, each identical pixel for
> pixel.
>
> **Things to know about the original notebook:** It runs cleanly from top to bottom, but its saved
> outputs don't all come from such a run. Cells were run out of order, and 8 executions aren't
> visible in the file.

In an earlier session (0.1.0) on the scikit-learn notebook it kept a real bug on purpose and said so:

> **The notebook has a bug, and I kept it on purpose.** One PCA object is shared by both
> `unscaled_clf` and `scaled_clf`. [...] If you want that fix, I'll capture a new reference from
> the fixed notebook and report the new numbers.


## A real run

The "Importance of Feature Scaling" notebook from the scikit-learn 1.9.1 example gallery, captured
with `nb2p capture plot_scaling_importance.ipynb --out evidence/reference --repeat 2`
(artifact list trimmed):

```
Python 3.12.13: ~/Downloads/notebook-to-pipeline/examples/.venv/bin/python (virtualenv found at ~/Downloads/notebook-to-pipeline/examples/.venv)
Top-to-bottom run: OK, 7/7 code cells in 36.439 s
Captured 26 artifacts:
  X                            dataframe  a676a863527a
  y                            series     55c53e167556
  ...
  y_proba                      ndarray    260abb10bbbb
  y_proba_scaled               ndarray    71b105b5e066
[warning] shared_object: After the run, `pca`, `unscaled_clf[0]`, `scaled_clf[1]` are one and the same sklearn.decomposition._pca.PCA object. Fitting or changing it through one name changed it for all of them.
[info] identical_artifacts: `pca`, `scaled_pca` have identical content after the run. If the notebook treats them as different results, check for shared objects or a step that was meant to differ.
Determinism check (2 runs): every artifact reproduced
Figures recorded: 3 (rendered as PNG for comparison): 1 (KNN without scaling; KNN with scaling), 2 (Weights of the first principal component), 3 (Unscaled training dataset after PCA; Standardized training dataset after PCA)
Printed output: 10 non-empty lines recorded
Reference: evidence/reference
```

The notebook builds its "unscaled" and "standardized" pipelines around the same `PCA` object, so
fitting the second one refits the PCA inside the first. A hand-written pipeline that keeps this
behavior verifies as EQUIVALENT on all 26 artifacts. Giving the unscaled pipeline its own PCA is a
deliberate change, and `verify` shows exactly what it touches (3 of the 26 rows shown):

```
pca                      estimator  FAIL differs    first difference at pca['fitted']['components_'][0,0]: reference 0.13443022714615663, candidate 0.001763429172014044, 46 differences in total
y_pred                   ndarray    FAIL differs    first difference at y_pred[2]: reference 0, candidate 1, 34 differences in total
y_pred_scaled            ndarray    PASS identical  hash match
Verdict: DIFFERS (4 of 26 compared outputs differ; not counted: 3 not compared)
```

The unscaled test accuracy the example prints, 35.19%, becomes 74.07% with its own PCA; the
standardized pipeline stays at 96.30%. (The 3 uncounted rows are the figures: that hand-written
pipeline does not plot.) The mechanical draft from `nb2p scaffold` verifies as EQUIVALENT on this
notebook (26 variables and 3 figures) and on the pandas-cookbook one (6 variables and 5 figures; since
0.1.2 also 4 values the notebook only displayed, 15 outputs in all, see
[the end-to-end run](../examples/README.md#the-scaffolded-project-end-to-end)).
All of this, plus a notebook broken by hidden state, is in [examples/](../examples/README.md) with the
full reports.


## Three real notebooks, one command each

Run with `nb2p pipeline <notebook> --repeat 2` on an Apple M4 MacBook, on three public notebooks
this repository had not used before (CPU only, each in its own directory with its data):

- **scikit-learn "Recognizing hand-written digits"** (SVM on the bundled digits dataset, BSD-3;
  converted from the gallery `.py`, so no saved execution counts, like an agent writes). EQUIVALENT:
  **15 outputs locked** (12 variables and 3 figures). The tool flagged the unseeded `train_test_split`
  and found `disp` (a `ConfusionMatrixDisplay`) changes run to run, so it left that one out instead of
  failing. `--refactor` with `claude` took 2 passes (the first changed an output and was rejected) and
  cost **$0.26**.
- **scikit-learn "Nearest Neighbors regression"** (KNN on synthetic data, BSD-3; converted, no
  execution counts). EQUIVALENT: **5 outputs locked**. It caught the unseeded `np.random.rand` that
  makes `y` unreproducible and left it out, and did not propose the loop's temporary variables (`knn`,
  `y_`, `i`, `weights`) as outputs. `--refactor` with `claude` took 1 pass and cost **$0.15**.
- **pandas-cookbook "which weekday people bike the most"** (groupby on a small bikes CSV, CC BY-SA;
  the real notebook, with saved execution counts). NOT EQUIVALENT: **1 of 13 outputs differ**. The
  notebook's execution counts run up to 38 with only 12 cells saved (26 hidden runs), `bikes`,
  `berri_bikes` and `weekday_counts` are each defined from scratch in more than one cell, and a clean
  top-to-bottom run gives one displayed table (`displayed_cell_8`) an extra `weekday` column that the
  saved output did not have. The tool points at that column and explains the hidden state behind it.

Two refactors spent **$0.41** of agent credit in all. The hidden-state findings on the digits and KNN
notebooks (no execution counts) come from static cell-order analysis: a name used before any earlier
cell defines it, a name redefined from scratch in a later cell that earlier cells depend on, and saved
cell outputs that disagree with a clean rerun.


## How it works

- **pipeline** runs analyze, capture, scaffold, verify and report in one step and prints the
  Reproducibility Report (verdict, outputs locked, ranked findings, package path, the exact test that
  locks the outputs) plus a card (SVG and PNG, rendered with resvg-py, a pure wheel). With
  `--refactor` it drives `claude -p` or `codex exec` to refactor the scaffold, verifying after each
  pass and keeping only an equivalent result; it prints the plan and spends nothing without `--yes`.
- **analyze** parses each cell with Python's `ast` after IPython's own input transformer (so
  `%magics` and `!shell` lines are understood), and builds a def/use graph across cells, including
  in-place mutation (`df.dropna(inplace=True)`, `model.fit(...)`, `x.append(...)`, item and
  attribute assignment) and mutation through functions defined in the notebook. Findings:
  use before definition, names that only a deleted cell defined, out-of-order and hidden
  executions from the saved execution counts, saved outputs computed from a different definition
  than a clean run would use, cross-cell mutation, estimators shared between scikit-learn
  pipelines, unseeded randomness, network and shell access. It proposes a split into
  load, clean, features, train, evaluate and report, and says which calls put each cell there.
- **capture** starts a new Jupyter kernel (`nbclient` + `ipykernel`, over a Unix socket on macOS
  and Linux) on your project's interpreter, runs every cell in order and stops at the first error.
  It saves the chosen variables with a content hash and a summary (shape, dtypes, column stats,
  fitted attributes), records files the notebook wrote, re-renders every matplotlib figure as a PNG
  at 72 dpi when Jupyter closes it, records what the notebook printed, compares the saved text
  outputs with the fresh run, reports objects reachable under several names, and with `--repeat N`
  reruns to find outputs that change between runs. A value a cell displays as its last expression
  (`df.describe()`, a score) is saved too, as `displayed_cell_<n>`, when it is data.
- **verify** runs the pipeline in the same interpreter (`file.py:func` or `module:func` returning a
  dict, or a script whose globals hold the results), saves the same artifacts and compares them in
  that interpreter, so pandas, numpy and scikit-learn objects load with the versions that made them.
  Fitted estimators are compared by parameters and fitted attributes. Figures the pipeline draws are
  rendered the same way and matched to the notebook's by pixels, then in order. Every failure shows
  the first differences with their path, for example `temperature.index[0]` or
  `pca['fitted']['components_'][0,0]`.
- **scaffold** writes `src/<package>/` with one module per proposed stage (the notebook code pasted
  into functions as a first draft, displayed values kept as `displayed_cell_<n>`),
  `pipeline.py:run()`, `tests/test_equivalence.py`, a Makefile, a `pyproject.toml` pinned to the
  captured versions and a GitHub Actions workflow. The test calls `uv tool run --from
  notebook-to-pipeline==<that version> nb2p verify` with the project's interpreter, so the project
  needs only pytest. For a uv project (`uv.lock`, a uv-made `.venv`, or a new folder when uv is
  installed) pytest goes in a dev dependency group and CI uses `astral-sh/setup-uv`; for a pip
  project it writes `requirements.txt` and `requirements-dev.txt` (pytest and uv) and CI uses
  `actions/setup-python`, both with the Python version of the reference run.
  [`examples/scaffold_e2e.sh`](../examples/scaffold_e2e.sh) checks both kinds end to end.
- **report** writes `report.md` and `report.json`: notebook hash, interpreter and package versions,
  the top-to-bottom result, hidden-state findings, the per-artifact and per-figure tables, the
  verdict and the limits.

The interpreter is chosen in this order: `--python`, `$NB2P_PYTHON`, a `.venv` next to the
notebook or in a parent directory, then the one running `nb2p`. If the notebook needs a package that
interpreter lacks, `capture` says so and how to fix it.

Exit codes: `capture` 0 when the notebook runs, 3 when it fails. `verify` 0 equivalent, 1 differs,
3 pipeline failed, 4 reference invalid.


## Setup for agents

```
uvx notebook-to-pipeline setup          # shows what it would change
uvx notebook-to-pipeline setup --yes    # applies it
```

It detects Claude Code, Codex and Cursor and registers the MCP server (`uvx notebook-to-pipeline mcp`)
with each: `claude mcp add --scope user`, a `[mcp_servers.notebook-to-pipeline]` table in
`~/.codex/config.toml`, an entry in `~/.cursor/mcp.json`. It copies the agent skill to
`~/.claude/skills/` and `~/.codex/skills/`. Files are backed up before they are edited and a second
run changes nothing. `--project DIR` writes a project `.mcp.json` instead.

MCP tools: `pipeline` (the one-call fast path), `analyze_notebook`, `capture_reference`,
`verify_pipeline`, `scaffold_pipeline`, `write_report`. Each result carries `next_steps`. The
`pipeline` MCP tool runs the whole flow and returns the Reproducibility Report; it does not drive a
second agent, since the agent calling it does the refactor. The skill (`skills/notebook-to-pipeline/SKILL.md`)
tells the agent to capture before changing anything, verify after every step, and never change
logic to make outputs match without saying so.


## What it can't do

- Figures are compared only for matplotlib (pandas and seaborn plots included), and only when the
  pipeline draws figures too; otherwise they are listed as not compared. They are compared pixel by
  pixel, so a different matplotlib or font version will show up as a difference. Plotly, Bokeh and
  Altair charts are not compared.
- A value that was only printed is checked line by line against the pipeline's output, but that
  check is not counted in the verdict. A value a cell displayed as its last expression is compared
  when it is data and the pipeline returns it as `displayed_cell_<n>` (the scaffold draft does);
  otherwise it is listed as not returned. Values shown with `display()`, rich-only output such as
  `df.style`, and plot handles are not compared.
- The generated equivalence test needs uv (installed, or `pip install uv`) and, the first time,
  network access to fetch the pinned notebook-to-pipeline. Without uv it skips with a message, and
  under `CI` it fails instead.
- `scaffold` pins only the packages the notebook imports, to the versions of the reference run.
  Their own dependencies (scipy under scikit-learn, for example) are not pinned.
- Static analysis does not follow `exec`, `eval`, `%run`, imports of local modules or aliases
  (`b = a; b.append(1)`). Shared objects of that kind are caught at runtime only if both names
  are captured.
- Equivalence is shown for this data in this environment. A different input file or library
  version can still change results, and so can a different CPU: with references captured on an
  Apple M4, the generated workflow passed on GitHub's runners for the pandas-cookbook notebook but
  failed 1 of 29 outputs for the scikit-learn one (an ill-conditioned `LogisticRegressionCV` fit,
  fifth significant digit), on both ubuntu-latest and macos-latest. For numerically sensitive
  notebooks, capture the reference on the machine that runs CI, or add a tolerance you can justify
  to the generated test (`--rtol`) and say so. Details in [examples/](../examples/README.md).
- Outputs that change from run to run (unseeded randomness, timings) cannot be verified. `--repeat`
  finds them; it does not fix them.
- The stage proposal is a heuristic starting point and `scaffold` produces a mechanical draft. The
  refactor itself is the agent's job.
- Plain Python kernels only. No R or Julia notebooks, no Spark or remote kernels.
