from pathlib import Path
from math import isclose
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dissolution_graphs import DISSOLUTION, VALIDATION, parse_csv, compare, validation
from dissolution_graphs_ui import DEMO_D, DEMO_V

def fails(function, code):
    try:
        function()
    except ValueError as e:
        assert str(e).split(":")[0] == code, e
    else:
        raise AssertionError(code)

d = parse_csv(DEMO_D, DISSOLUTION)
v = parse_csv(DEMO_V, VALIDATION)
vals, n = compare(d, "DEMO", "pH4.5", "02", "R", "T")
assert [x['delta'] for x in vals] == [-9,-9,-3,0]
assert n == {'reference':3,'test':3}
fails(lambda: compare(d, "DEMO", "pH4.5", "01", "R", "T"), "missing_group")
fails(lambda: compare(d[:-1], "DEMO", "pH4.5", "02", "R", "T"), "grid")
fails(lambda: compare(d, "DEMO", "different", "02", "R", "T"), "missing_group")
fails(lambda: parse_csv(DEMO_D+"\n"+DEMO_D.splitlines()[1], DISSOLUTION), "duplicate")
fails(lambda: parse_csv(",".join(DISSOLUTION)+"\nM,C,test,L,R,U,1,NaN", DISSOLUTION), "numeric")
fails(lambda: parse_csv(",".join(VALIDATION)+"\nM,C,L,R,P,I,1,0", VALIDATION), "reference")
detail, summary = validation(v)
assert len(detail) == 18 and len(summary) == 6
test = parse_csv(",".join(VALIDATION)+"\nM,C,L,R,P,I1,8,10\nM,C,L,R,P,I2,12,10\nM,C,L,R,Q,I1,10.2,10", VALIDATION)
individual, aggregate = validation(test)
assert len(individual) == 2 and individual[0]['recovery'] == 100 and aggregate[0]['n'] == 2
assert isclose(aggregate[0]['mean_recovery'], 101)
assert isclose(aggregate[0]['rsd'], 1.40021144749811)
assert validation(test[:2])[1][0]['rsd'] is None
fails(lambda: validation([*test[:-1],dict(test[-1],expected=11)]), "expected_mismatch")
print('Dissolution, precision and accuracy numerical checks passed')

from streamlit.testing.v1 import AppTest
for lang in ['en', 'ko']:
    app=AppTest.from_file(str(ROOT/'streamlit_app.py'))
    app.query_params.update(enter='1',page='method',lang=lang)
    app.run(timeout=25)
    assert not app.exception, [e.message for e in app.exception]
    # The product now opens in compact setup. Follow the user's actual route
    # to the detailed workspace before looking for its dissolution controls.
    app.toggle(key='am_advanced_mode').set_value(True)
    app.run(timeout=25)
    assert not app.exception, [e.message for e in app.exception]
    key=next(w.key for w in app.radio if w.key and w.key.endswith('_mode') and w.key.startswith('dgraph_'))
    app.radio(key=key).set_value("demo")
    app.run(timeout=25)
    assert not app.exception, [e.message for e in app.exception]
    assert len(app.get("arrow_vega_lite_chart")) + len(app.get("vega_lite_chart")) >= 5, [x.type for x in app]
    assert any(('Synthetic data' if lang=='en' else '가상 데이터') in w.value for w in app.warning)
    assert not any('Within entered limit' in str(x.value) or '입력 기준 이내' in str(x.value) for x in app.dataframe)
    print(f'{lang}: all five charts rendered; synthetic output cannot give a verdict')
