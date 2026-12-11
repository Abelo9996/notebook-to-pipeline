from __future__ import annotations

import ast
import json

import numpy as np
import pandas as pd
import pytest

from notebook_to_pipeline.runtime import nb2p_compare as cmp
from notebook_to_pipeline.runtime import nb2p_probe as probe


def check(a, b, **opts):
    acc = cmp.Acc(cmp._opts(opts))
    ok = cmp.compare_values(a, b, "x", acc)
    return ok, acc


def test_floats_within_tolerance_and_nan():
    ok, acc = check(1.0, 1.0 + 1e-12)
    assert ok and acc.inexact
    assert check(float("nan"), float("nan"))[0]
    assert not check(1.0, 1.001)[0]
    assert check(1.0, 1.001, rtol=1e-2)[0]


def test_complex_infinity_requires_matching_values():
    reference = complex(float("inf"), 1.0)
    assert check(reference, reference)[0]
    for changed in (2 + 1j, complex(-float("inf"), 1), complex(float("inf"), 2)):
        assert not check(reference, changed)[0]
        assert not check(changed, reference)[0]
    assert not check(complex(1, float("inf")), 1 + 2j)[0]
    assert check(2 + 1j, 2 + 1.000000001j)[0]


def test_infinite_error_statistics_are_valid_json():
    _, acc = check(complex(float("inf"), 0), 2 + 0j)
    result = cmp._result("spectrum", "scalar", "differs", "changed", acc)
    decoded = json.loads(json.dumps(result, allow_nan=False))
    assert decoded["max_abs_diff"] == decoded["max_rel_diff"] == "inf"


def test_exact_types_for_ints_strings_bools():
    assert not check(1, 2)[0]
    assert not check("a", "b")[0]
    ok, acc = check(1, 1.0)
    assert not ok and "type changed" in acc.diffs[0]["why"]
    assert not check(True, 1)[0]


def test_nested_containers_report_path():
    ok, acc = check({"a": [1, 2, {"b": 3.0}]}, {"a": [1, 2, {"b": 4.0}]})
    assert not ok
    assert acc.diffs[0]["path"] == "x['a'][2]['b']"


def test_arrays():
    a = np.arange(6, dtype=float).reshape(2, 3)
    assert check(a, a + 1e-13)[0]
    b = a.copy()
    b[1, 2] = 99
    ok, acc = check(a, b)
    assert not ok and acc.diffs[0]["path"] == "x[1,2]"
    assert not check(a, a.astype(np.float32))[0]
    assert check(a, a.astype(np.float32), check_dtype=False)[0]
    assert not check(a, a.reshape(3, 2))[0]


def test_repeated_dataframe_columns_compare_each_occurrence():
    frame = pd.DataFrame([[10, 20, 30], [11, 21, 31]], columns=["a", "b", "a"])
    changed = frame.copy()
    changed.iloc[0, 2] = 99
    ok, acc = check(frame, changed)
    assert not ok and acc.diffs[0]["reference"] == "30"
    assert "('a', 2)" in acc.diffs[0]["path"]
    assert list(frame.columns) == ["a", "b", "a"]

    reordered = frame.iloc[::-1, [0, 2, 1]]
    assert check(frame, reordered, ignore_column_order=True, ignore_row_order=True)[0]
    assert not check(frame, reordered, ignore_column_order=True)[0]
    assert not check(frame, changed.iloc[:, [0, 2, 1]], ignore_column_order=True)[0]
    assert not check(frame, frame.set_axis(["a", "b", "b"], axis=1), ignore_column_order=True)[0]

    different_dtype = pd.concat([frame.iloc[:, :2], frame.iloc[:, 2].astype(float)], axis=1)
    assert not check(frame, different_dtype)[0]
    assert check(frame, different_dtype, check_dtype=False)[0]


def test_dataframe_values_and_first_difference():
    a = pd.DataFrame({"k": ["a", "b", "c"], "v": [1.0, 2.0, 3.0]})
    b = a.copy()
    b.loc[1, "v"] = 2.5
    ok, acc = check(a, b)
    assert not ok
    assert acc.diffs[0]["path"] == "x[row 1, 'v']"
    assert acc.mismatches == 1


def test_dataframe_integers_compare_exactly_even_with_loose_float_tolerance():
    a = pd.DataFrame({"count": [100_000_000], "id": [2**60], "value": [1.0]})
    b = a.assign(count=a["count"] + 1, id=a["id"] + 1, value=1.00001)
    ok, acc = check(a, b, rtol=0.1)
    assert not ok
    assert [d["path"] for d in acc.diffs] == ["x[row 0, 'count']", "x[row 0, 'id']"]
    assert check(a, a.assign(value=1.00001), rtol=0.1)[0]


def test_nullable_integer_series_preserve_precision_and_missing_values():
    a = pd.Series([2**63 + 1, None, 0], dtype="UInt64")
    assert check(a, a.copy())[0]
    b = pd.Series([2**63, 0, None], dtype="UInt64")
    ok, acc = check(a, b)
    assert not ok and acc.mismatches == 3
    assert acc.diffs[0]["reference"] == str(2**63 + 1)
    assert acc.diffs[0]["candidate"] == str(2**63)


def test_integer_series_with_dtype_check_disabled():
    a = pd.Series([2**60, 0], dtype="int64")
    b = a.astype("uint64")
    assert check(a, b, check_dtype=False)[0]
    b.iloc[0] += 1
    assert not check(a, b, check_dtype=False)[0]


def test_column_order_option_does_not_coerce_numeric_headers_to_strings():
    reference = pd.DataFrame([[1, 2]], columns=[7, "other"])
    candidate = pd.DataFrame([[2, 1]], columns=["other", "7"])
    ok, acc = check(reference, candidate, ignore_column_order=True)
    assert not ok and acc.diffs[0]["why"] == "columns differ"
    assert "missing: ['7']" in acc.diffs[0]["reference"]
    assert ast.literal_eval(acc.diffs[0]["candidate"]) == """extra: ["'7'"]"""


def test_dataframe_schema_checks():
    a = pd.DataFrame({"k": [1, 2], "v": [1.0, 2.0]})
    ok, acc = check(a, a[["v", "k"]])
    assert not ok and acc.diffs[0]["why"] == "column order differs"
    assert check(a, a[["v", "k"]], ignore_column_order=True)[0]
    ok, acc = check(a, a.assign(k=a["k"].astype(float)))
    assert not ok and acc.diffs[0]["why"] == "dtype differs"
    ok, acc = check(a, a.iloc[:1])
    assert not ok and acc.diffs[0]["why"] == "row count differs"
    ok, acc = check(a, a.drop(columns="v"))
    assert not ok and acc.diffs[0]["why"] == "columns differ"


def test_dataframe_row_order_and_index():
    a = pd.DataFrame({"k": [3, 1, 2], "v": [0.3, 0.1, 0.2]})
    shuffled = a.sort_values("k")
    ok, _ = check(a, shuffled)
    assert not ok
    assert check(a, shuffled, ignore_row_order=True)[0]
    assert not check(a, a.reset_index(drop=True).set_axis([10, 11, 12]))[0]
    assert check(a, a.set_axis([10, 11, 12]), ignore_index=True)[0]


def test_series_and_name():
    s = pd.Series([1.0, 2.0], name="a")
    assert check(s, s + 1e-14)[0]
    ok, acc = check(s, s.rename("b"))
    assert not ok and acc.diffs[0]["why"] == "series name differs"


def test_estimator_state_is_compared_by_fitted_values():
    from sklearn.linear_model import LinearRegression

    X = np.arange(10, dtype=float).reshape(-1, 1)
    m1 = LinearRegression().fit(X, 2 * X.ravel())
    m2 = LinearRegression().fit(X, 2 * X.ravel())
    m3 = LinearRegression().fit(X, 3 * X.ravel())
    s1, s2, s3 = (probe.estimator_state(m) for m in (m1, m2, m3))
    assert probe.value_hash(s1) == probe.value_hash(s2)
    ok, acc = check(s1, s3)
    assert not ok and "coef_" in acc.diffs[0]["path"]


def test_value_hash_ignores_dict_order_but_not_values():
    assert probe.value_hash({"a": 1, "b": 2}) == probe.value_hash({"b": 2, "a": 1})
    assert probe.value_hash({"a": 1}) != probe.value_hash({"a": 2})
    df = pd.DataFrame({"a": [1, 2]})
    assert probe.value_hash(df) == probe.value_hash(df.copy())
    assert probe.value_hash(df) != probe.value_hash(df.rename(columns={"a": "b"}))


def test_classify_skips_non_data():
    import math

    assert probe.classify(math)[0] is None
    assert probe.classify(len)[0] is None
    assert probe.classify(lambda: 1)[0] is None
    assert probe.classify(pd.DataFrame())[0] == "dataframe"
    assert probe.classify(np.float64(1.0))[0] == "scalar"


def test_categorical_metadata_survives_capture_hash_shortcut(tmp_path):
    def capture(name, series):
        root = tmp_path / name
        root.mkdir()
        manifest = probe.dump({"series": series, "frame": series.to_frame()}, None, str(root))
        return root, {entry["name"]: entry for entry in manifest["artifacts"]}

    def categorical(levels, ordered=True):
        return pd.Series(pd.Categorical(["low", "high"], categories=levels, ordered=ordered))

    levels = ["low", "medium", "high"]
    ref, before = capture("before", categorical(levels))
    for number, changed in enumerate(
        [categorical(levels[::-1]), categorical(["low", "high"]), categorical(levels, False)]
    ):
        cand, after = capture(str(number), changed)
        for key in before:
            strict = cmp.compare_artifact(before[key], after[key], ref, cand, cmp._opts({}))
            assert strict["status"] == "differs"
            assert "dtype differs" in strict["detail"]
            relaxed = cmp.compare_artifact(
                before[key], after[key], ref, cand, cmp._opts({"check_dtype": False})
            )
            assert relaxed["passed"]
    assert probe.value_hash(categorical(levels, False)) == probe.value_hash(
        categorical(levels[::-1], False)
    )


@pytest.mark.parametrize("nested", [False, True])
def test_captured_categorical_row_indexes(tmp_path, nested):
    import pandas as pd

    from notebook_to_pipeline.runtime import nb2p_compare as cmp
    from notebook_to_pipeline.runtime import nb2p_probe as probe

    def capture(key, levels):
        index = pd.CategoricalIndex(["low", "high"], categories=levels, ordered=True, name="rank")
        if nested:
            index = pd.MultiIndex.from_arrays([[1, 1], index], names=["batch", "rank"])
        series = pd.Series([1, 2], index=index)
        values = {"index": index, "frame": series.to_frame("value"), "series": series}
        dest = tmp_path / key
        rows = probe.dump(values, list(values), str(dest))["artifacts"]
        return dest, {row["name"]: row for row in rows}

    ref, before = capture("ref", ["low", "unused", "high"])
    for i, levels in enumerate([["high", "unused", "low"], ["low", "high"]]):
        cand, after = capture(str(i), levels)
        for name, entry in before.items():
            strict = cmp.compare_artifact(entry, after[name], ref, cand, cmp._opts({}))
            assert strict["status"] == "differs" and "index dtype differs" in strict["detail"]
            options = [{"check_dtype": False}]
            if name != "index":
                options.extend(
                    [{"ignore_index": True}, {"check_dtype": False, "ignore_row_order": True}]
                )
            for opts in options:
                assert cmp.compare_artifact(entry, after[name], ref, cand, cmp._opts(opts))[
                    "passed"
                ]


@pytest.mark.parametrize("nested", [False, True])
def test_captured_categorical_column_metadata(tmp_path, nested):
    def capture(name, levels):
        axis = pd.CategoricalIndex(["low", None], categories=levels, ordered=False)
        if nested:
            axis = pd.MultiIndex.from_arrays([axis, [1, 2]])
        root = tmp_path / name
        frame = pd.DataFrame([[12, 4]], columns=axis)
        return root, probe.dump({"frame": frame}, ["frame"], str(root))["artifacts"][0]

    ref, original = capture("ref", ["low", "unused", "high"])
    same, reordered = capture("same", ["high", "unused", "low"])
    assert original["hash"] == reordered["hash"]
    assert cmp.compare_artifact(original, reordered, ref, same, cmp._opts({}))["passed"]
    cand, changed = capture("removed", ["low", "high"])
    for opts in [{}, {"ignore_index": True}, {"ignore_column_order": True}]:
        result = cmp.compare_artifact(original, changed, ref, cand, cmp._opts(opts))
        assert result["status"] == "differs" and "column index dtype differs" in result["detail"]
    relaxed = cmp.compare_artifact(original, changed, ref, cand, cmp._opts({"check_dtype": False}))
    assert relaxed["passed"]
