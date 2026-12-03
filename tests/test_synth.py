import pandas as pd, pytest
from elliott.synth import synth_path, mirror

def test_synth_path_hits_targets_at_leg_boundaries():
    df = synth_path([100, 130, 115], bars_per_leg=20)
    assert len(df) == 41
    assert df['close'].iloc[[0, 20, 40]].tolist() == pytest.approx([100, 130, 115])
    assert df.index[1] - df.index[0] == pd.Timedelta('15min')
    assert (df['high'] >= df[['open', 'close']].max(axis=1)).all()

def test_mirror_reflects_in_log_space():
    m = mirror([100, 130, 115])
    assert m == pytest.approx([100, 100 ** 2 / 130, 100 ** 2 / 115])
    assert mirror(m) == pytest.approx([100, 130, 115])
