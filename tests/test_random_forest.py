"""The Random Forest must never see the value it predicts, and must build features the same way
when training and when forecasting."""
import numpy as np
import pytest
from sklearn.ensemble import RandomForestRegressor

from app.forecasting import model as M

# Deliberately irregular, so a leaked value cannot hide behind a constant slope.
Y = np.array([10.0, 13.0, 11.5, 17.0, 16.0, 22.0, 21.0, 27.5, 30.0, 29.0, 36.0])
YEARS = tuple(range(2015, 2026))


@pytest.mark.parametrize("t", range(M.RF_MIN_HISTORY, len(Y)))
def test_training_row_does_not_depend_on_its_target_or_later_values(t):
    X, _ = M._rf_training_data(Y)
    changed = Y.copy()
    changed[t:] += 1_000_000.0
    X_changed, _ = M._rf_training_data(changed)
    row = t - M.RF_MIN_HISTORY
    np.testing.assert_array_equal(X[row], X_changed[row])


def test_training_rows_and_targets_are_aligned():
    X, target = M._rf_training_data(Y)
    np.testing.assert_array_equal(target, Y[M.RF_MIN_HISTORY:])
    assert len(X) == len(target) == len(Y) - M.RF_MIN_HISTORY
    for row, t in zip(X, range(M.RF_MIN_HISTORY, len(Y))):
        assert row[0] == t
        assert row[1] == Y[t - 1]
        assert row[2] == pytest.approx(np.mean(np.diff(Y[:t][-M.RF_SLOPE_WINDOW:])))


def test_training_and_forecasting_use_the_same_feature_definition(monkeypatch):
    feature_calls, fitted = [], {}
    real_features, real_fit = M._rf_features, RandomForestRegressor.fit

    def spy_features(past):
        feature_calls.append(np.array(past, copy=True))
        return real_features(past)

    def spy_fit(self, X, y, *args, **kwargs):
        fitted.update(X=np.array(X, copy=True), y=np.array(y, copy=True), forest=self)
        return real_fit(self, X, y, *args, **kwargs)

    monkeypatch.setattr(M, "_rf_features", spy_features)
    monkeypatch.setattr(RandomForestRegressor, "fit", spy_fit)
    horizon = 3
    result = M._fit_series.__wrapped__(YEARS, tuple(Y), horizon)  # bypass the cache

    n, n_train = len(Y), len(Y) - M.RF_MIN_HISTORY
    np.testing.assert_array_equal(fitted["X"], [real_features(Y[:t]) for t in range(M.RF_MIN_HISTORY, n)])
    np.testing.assert_array_equal(fitted["y"], Y[M.RF_MIN_HISTORY:])

    forecast_calls = feature_calls[n_train:]
    assert [len(c) for c in forecast_calls] == [n, n + 1, n + 2]
    history = Y.copy()
    drift = M._recent_slope(Y)
    for step, seen in enumerate(forecast_calls):
        np.testing.assert_array_equal(seen, history)  # observed values, then earlier forecasts only
        forest_value = fitted["forest"].predict([real_features(history)])[0]
        expected = 0.35 * forest_value + 0.65 * (history[-1] + drift)
        assert result["random_forest"][step] == pytest.approx(expected)
        history = np.append(history, result["random_forest"][step])


def test_fast_single_row_prediction_matches_sklearn():
    X, target = M._rf_training_data(Y)
    rf = RandomForestRegressor(n_estimators=80, max_depth=4, random_state=42).fit(X, target)
    for row in ([11, 36.0, 3.0], [2, 13.0, 3.0], [40, 500.0, -7.0]):
        assert M._forest_predict_one(rf, row) == pytest.approx(rf.predict([row])[0], rel=1e-12)


@pytest.mark.parametrize("model_type", ["ensemble", "holt", "ridge", "random_forest"])
def test_forecast_does_not_depend_on_how_many_years_are_requested(model_type):
    years = np.array(YEARS)
    one = M._forecast_series(years, Y, [2030], model_type, [0, None])
    many = M._forecast_series(years, Y, list(range(2026, 2051)), model_type, [0, None])
    assert one[2030] == many[2030]
