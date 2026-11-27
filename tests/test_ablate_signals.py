"""Bỏ một tín hiệu của (19): đúng thừa số đó thành 1, giữ NaN."""

import importlib.util
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("ablate_signals", Path(__file__).resolve().parents[1] / "scripts" / "ablate_signals.py")
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)


def test_drop_signal_chi_bo_dung_mot_thua_so():
    sig = [np.array([0.5]), np.array([1.0]), np.array([0.1]), np.array([0.4]), np.array([0.6]), np.array([0.8])]
    full = ab.drop_signal("none")(*sig, 2.0, 0.2, True)
    for i, name in enumerate(ab.SIGNALS):
        neutral = [x.copy() for x in sig]
        neutral[i] = np.array([ab.NEUTRAL.get(name, 1.0)])
        got = ab.drop_signal(name)(*sig, 2.0, 0.2, True)
        assert np.allclose(got, ab.ORIGINAL(*neutral, 2.0, 0.2, True)) and got[0] > full[0]
