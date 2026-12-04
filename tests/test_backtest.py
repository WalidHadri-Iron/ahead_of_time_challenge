from types import SimpleNamespace

import numpy as np
import pytest

from scripts.demo import backtest, make_series


class RecordingForecaster:
    def forecast(self, context, prediction_length):
        self.context = context.copy()
        prediction = np.full((1, 1, prediction_length), context[-1])
        return SimpleNamespace(median=prediction, quantile=lambda _: prediction)


def test_holdout_never_reaches_forecaster():
    frame = make_series()
    frame.loc[frame.index[-48:], "value"] = 9999
    forecaster = RecordingForecaster()
    result, metrics = backtest(frame, forecaster)
    np.testing.assert_array_equal(
        forecaster.context, frame.value.iloc[:-48].to_numpy(dtype=np.float32)
    )
    assert 9999 not in forecaster.context
    assert (result.actual == 9999).all()
    assert metrics["horizon"] == 48
    assert metrics["timestral_mae"] > 9000


def test_seasonal_baseline_uses_history_only():
    frame = make_series()
    result, _ = backtest(frame, RecordingForecaster())
    expected = np.tile(frame.value.iloc[-72:-48].to_numpy(dtype=np.float32), 2)
    np.testing.assert_array_equal(result.seasonal_naive, expected)


@pytest.mark.parametrize("horizon", [0, -1, 384, 361])
def test_rejects_invalid_split(horizon):
    with pytest.raises(ValueError):
        backtest(make_series(), RecordingForecaster(), horizon=horizon)
