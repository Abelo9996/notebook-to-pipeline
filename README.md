# notebook-to-pipeline

Jupyter pipeline builder for Python. Run a notebook in a clean kernel, refactor it into stages and verify the outputs after each change.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/recorded-result.png">
  <img src="docs/workflow.gif" alt="The original snowfall pipeline reproduces the notebook outputs. The month-start substitution is flagged as different." width="880">
</picture>

[Reproduce the Pandas Cookbook example](examples/pandas-cookbook-snowiest-month/) · [Original scikit-learn digits card](docs/pipeline-card.png) · [Download the interactive view](docs/recorded-result.html).

The example card shows whether the generated pipeline reproduced all 15 recorded outputs.

## Run it on a notebook

```
uvx notebook-to-pipeline pipeline analysis.ipynb --refactor
```

`pipeline` runs the whole flow in one step: it analyzes the notebook, runs it top to bottom in a
fresh kernel and records the outputs, scaffolds a package, verifies the scaffold reproduces the
outputs, and writes a report. With `--refactor` it then drives your installed agent CLI
(`claude -p` or `codex exec`) to refactor the scaffold into proper stages, re-verifying after every
pass with the output-lock as the guardrail. A pass that changes any output is rejected and the diff
is fed back; a refactor that changes the results is never kept. It ends with a one-screen
Reproducibility Report and a shareable card.

In this scikit-learn digits example, the first refactor changed an output. The second reproduced all 15 checked outputs. Here is the recorded run.

```
$ nb2p pipeline plot_digits_classification.ipynb --repeat 2 --refactor --agent claude --max-rounds 2 --yes
Analyzing plot_digits_classification.ipynb: 7 code cells.
Capturing the reference (running top to bottom in a fresh kernel)...
Scaffolding the pipeline into plot_digits_classification-pipeline/ ...
Verifying the scaffold reproduces the reference...

Refactor plan:
  agent: claude (model sonnet)
  up to 2 pass(es); the outputs are verified after each, and a pass that changes any output is rejected and reverted.
  This spends on your agent account.
  pass 1/2: asking claude to refactor...
    claude finished (9 turns), cost $0.1543. Verifying...
    pass 1: DIFFERS (1 of 15 compared outputs differ; not counted: 1 unstable).
  pass 2/2: asking claude to refactor...
    claude finished (4 turns), cost $0.1031. Verifying...
    pass 2: EQUIVALENT. Keeping this refactor.

Reproducibility Report: plot_digits_classification.ipynb
========================================================
EQUIVALENT - 15 outputs locked (12 variables, 3 figures)

Findings (5 total, ranked):
  [info] hidden state: The notebook has no saved execution counts (outputs were cleared or it was never run), so execution-order checks were skipped.
  ...
  [warning] nondeterminism: 1 artifact(s) change between runs and cannot be verified: disp
  [warning] nondeterminism: cell 5 uses randomness without a fixed seed: train_test_split() without random_state.

Pipeline:  plot_digits_classification-pipeline
Lock test: cd plot_digits_classification-pipeline && uv run pytest -q
           (tests/test_equivalence.py)
Card:      plot_digits_classification-pipeline/card.png
Report:    plot_digits_classification-pipeline/report.md

Refactor:  refactored by claude in 2 pass(es), EQUIVALENT, cost $0.2573
```

The recording used Claude on an Apple M4 MacBook. The accepted refactor splits the notebook into `load`, `train`, `evaluate`
and `report` stages, with 15 outputs (12 variables and 3 figures) locked by `tests/test_equivalence.py`.
Nothing is spent without `--yes`: without it, `--refactor` only prints the plan. The short command is
`nb2p`.

## The five verbs, if you want finer control

```
uvx notebook-to-pipeline analyze analysis.ipynb      # hidden-state problems, proposed modules
uvx notebook-to-pipeline capture analysis.ipynb      # fresh-kernel run, saves the reference
uvx notebook-to-pipeline verify --pipeline src/analysis/pipeline.py:run --reference analysis.ipynb
```

`verify` compares every output: exact for integers, strings and hashes, with a tolerance for floats,
column by column for DataFrames, fitted models by their learned attributes, and matplotlib figures
pixel by pixel. Every command ends with what to do next.

![nb2p capturing a notebook and catching a changed result](https://raw.githubusercontent.com/Abelo9996/notebook-to-pipeline/main/docs/demo.gif)

## Use it with your agent

[Use it with your agent in the reference](docs/REFERENCE.md#use-it-with-your-agent).

## A real run

[A real run in the reference](docs/REFERENCE.md#a-real-run).

## Three real notebooks, one command each

[Three real notebooks, one command each in the reference](docs/REFERENCE.md#three-real-notebooks-one-command-each).

## How it works

[How it works in the reference](docs/REFERENCE.md#how-it-works).

## Setup for agents

[Setup for agents in the reference](docs/REFERENCE.md#setup-for-agents).

## What it can't do

Verification compares the observed notebook artifacts. Start with a notebook that runs from top to bottom in a fresh kernel.

[What it can't do in the reference](docs/REFERENCE.md#what-it-cant-do).

## Privacy and safety

Everything runs on your machine. The tool makes no network calls and calls no LLM; the agent you
already use does the refactoring. The equivalence test that `scaffold` writes asks uv for the pinned
notebook-to-pipeline from PyPI the first time it runs. `capture` and `verify` execute the notebook and the pipeline with
your user's permissions, exactly as running them yourself would. References are stored as pickles,
so only verify against capture directories you created (see SECURITY.md). Evidence files replace
your home directory with `~`.

## License

MIT. The example notebooks keep their own licenses (CC BY-SA 4.0 and BSD 3-Clause), noted in each
example's `NOTICE.txt`.
