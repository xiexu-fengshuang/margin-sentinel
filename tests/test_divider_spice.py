"""Exercise the portable deck and parser without installing a simulator in CI."""
import hashlib
from pathlib import Path
import subprocess

import pytest

from margin_sentinel import spice
from margin_sentinel.dividers import solve


CASES = [
    dict(high_v=3.3, low_v=-.3, upper_ohm=1000, lower_ohm=2000, load_ohm=4000),
    dict(high_v=3.3, low_v=-.3, upper_ohm=1000, lower_ohm=2000, load_ohm=None),
]
# Two rows from ngspice-47, printed at numdgt=17.
OUTPUT = """No. of Data Rows : 1
MS_BEGIN
v(mid0) = 1.75714285714285756e+00
@ru0[i] = 1.54285714285714269e-03
@rd0[i] = 1.02857142857142904e-03
@ru0[p] = 2.38040816326530588e-03
@rd0[p] = 2.11591836734694025e-03
v(mid1) = 2.10000000000000009e+00
@ru1[i] = 1.20000000000000011e-03
@rd1[i] = 1.20000000000000011e-03
@ru1[p] = 1.44000000000000052e-03
@rd1[p] = 2.88000000000000052e-03
MS_END
ngspice-47 done
"""


def test_independent_resistors_and_load():
    text = spice.deck(CASES)
    assert text.isascii() and "\r" not in text and text.endswith(".end\n")
    assert text.count(".op\n") == 1
    assert "Rload0 mid0 lo0 " in text and "Rload1" not in text
    assert "Ru1 hi1 mid1 " in text and "Rd1 mid1 lo1 " in text
    big = spice.deck(CASES*200)
    assert big.count("print ") == 400 and "@rd399[p]" in big
    for bad in ([], CASES*257, [{"unexpected": 1, **CASES[0]}], [{}]):
        with pytest.raises(ValueError):
            spice.deck(bad)


def test_deck_accepts_no_untrusted_spice_text_or_bad_quantities():
    bad_fields = [("high_v", -.3), ("low_v", 5), ("upper_ohm", 0), ("lower_ohm", -1), ("load_ohm", 0)]
    for key in CASES[0]:
        for bad in (True, "1\n.extra", float("nan"), float("inf"), 10**400):
            bad_fields.append((key, bad))
    for key, value in bad_fields:
        with pytest.raises(ValueError):
            spice.deck([{**CASES[0], key: value}])


def test_batch_mode_in_isolated_directory(monkeypatch, tmp_path):
    exe = tmp_path/"mock simulator"
    exe.touch()

    def run(argv, **kwargs):
        assert argv == [str(exe.resolve()), "-n", "-b", "divider.cir"]
        assert kwargs["stdin"] == subprocess.DEVNULL and kwargs["timeout"] > 0
        assert kwargs["capture_output"] and not kwargs.get("shell")
        assert (Path(kwargs["cwd"])/argv[-1]).read_bytes() == spice.deck(CASES).encode("ascii")
        return subprocess.CompletedProcess(argv, 0, OUTPUT.replace("\n", "\r\r\n").encode(), b"")

    monkeypatch.setattr(subprocess, "run", run)
    result = spice.simulate(CASES, exe)
    assert result["version"] == "ngspice-47"
    assert result["deck_sha256"] == hashlib.sha256(spice.deck(CASES).encode()).hexdigest()
    measured = result["results"]
    assert measured[0]["upper_a"] > measured[0]["lower_a"]
    assert measured[1]["upper_a"] == measured[1]["lower_a"]
    expected = [{**r, **solve(r["high_v"], r["low_v"], r["upper_ohm"], r["lower_ohm"], r["load_ohm"])}
                for r in CASES]
    worst = spice.compare(CASES, expected, measured)
    assert worst.keys() == spice.ABS_TOL.keys()
    for k, err in worst.items():
        assert err == max(abs(x[k]-y[k]) for x, y in zip(expected, measured))


def test_incomplete_or_mislabeled_output_is_rejected():
    for label in ("v(mid1)", "@ru0[i]", "@rd0[p]"):
        with pytest.raises(ValueError):
            spice._parse(OUTPUT.replace(label, "wrong"), 2)
    for marker in ("MS_BEGIN", "MS_END"):
        with pytest.raises(ValueError):
            spice._parse(OUTPUT.replace(marker, ""), 2)
        with pytest.raises(ValueError):
            spice._parse(OUTPUT.replace(marker, marker+"\n"+marker), 2)
    for bad in ("NaN", "inf", "1e999", "0.3V", "1 2"):
        with pytest.raises(ValueError):
            spice._parse(OUTPUT.replace("1.75714285714285756e+00", bad), 2)
    with pytest.raises(ValueError):
        spice._parse(OUTPUT, 3)


def test_failed_or_suspicious_run(monkeypatch, tmp_path):
    with pytest.raises(ValueError):
        spice.simulate(CASES, tmp_path/"missing")
    exe = tmp_path/"fake"
    exe.touch()
    for code, output, err in ((1, OUTPUT, b""), (0, OUTPUT, b"fatal"), (0, OUTPUT.split("ngspice-")[0], b""),
                              (0, "Warning: incomplete\n"+OUTPUT, b"")):
        monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
            [], code, output.encode(), err))
        with pytest.raises(ValueError):
            spice.simulate(CASES, exe)


def test_compare_rejects_wrong_length_nonfinite_and_out_of_tolerance():
    rows = spice._parse(OUTPUT, 2)
    for bad in [None, rows[::-1], rows[:1], rows*2, [rows[0], {}]]:
        with pytest.raises(ValueError):
            spice.compare(CASES, rows, bad)
    for field in rows[0]:
        for value in (False, float("nan"), float("inf"), rows[0][field]*1.001):
            damaged = [{**rows[0], field: value}, rows[1]]
            with pytest.raises(ValueError):
                spice.compare(CASES, rows, damaged)
            with pytest.raises(ValueError):
                spice.compare(CASES, damaged, rows)
