from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dissolution_planning import estimate, next_check

checks = [
    (('pending', 'reproducible', 'comparable', 'met'), 'obtain_method'),
    (('verified', 'pending', 'comparable', 'met'), 'repeat_reference'),
    (('verified', 'unstable', 'comparable', 'met'), 'investigate_method'),
    (('verified', 'reproducible', 'mismatch', 'met'), 'align_conditions'),
    (('verified', 'reproducible', 'pending', 'met'), 'obtain_profiles'),
    (('verified', 'reproducible', 'comparable', 'pending'), 'apply_criteria'),
    (('verified', 'reproducible', 'comparable', 'not_met'), 'review_formulation'),
    (('verified', 'reproducible', 'comparable', 'met'), 'review_remaining'),
]
for vals, expected in checks:
    assert next_check(*vals) == expected, (vals, expected)
for values in ((None, 20, 'Q'), (10, None, 'Q'), (20, 10, 'Q'), (-1, 10, 'Q'), (10, 20, ''), (10, 20, '  '), (float('inf'), 20, 'Q'), (True, 20, 'Q')):
    assert estimate(*values) is None, values
assert estimate(0, 0, 'Q') == (0, 0)
assert estimate(10, 20, 'Q-1') == (10, 20)
print('18 decision and estimate checks passed')

from streamlit.testing.v1 import AppTest

app = AppTest.from_file(str(ROOT / 'streamlit_app.py'))
app.query_params.update(enter='1', page='method', lang='en')

def run():
    app.run(timeout=25)
    assert not app.exception, [e.message for e in app.exception]

def widget(kind, label):
    return next(w for w in getattr(app, kind) if w.label == label)

def says(word):
    return any(word in w.value for kind in ('markdown', 'caption', 'warning', 'info') for w in getattr(app, kind))

run()
app.toggle(key='am_advanced_mode').set_value(True)
run()
assert says('Obtain the original Japanese method')
method_label = 'Japanese method source'
widget('selectbox', method_label).set_value('verified')
run()
assert says('Obtain the original Japanese method')
widget('text_input', 'Evidence document and location · ' + method_label).set_value('Synthetic SOP section 1')
run()
assert says('Obtain individual curves')
repeat_label = 'Same-reference-lot repeats'
widget('selectbox', repeat_label).set_value('unstable')
run()
widget('text_input', 'Evidence document and location · ' + repeat_label).set_value('Synthetic repeat A')
run()
assert says('Investigate method transfer')
widget('text_input', 'Evidence document and location · ' + method_label).set_value('Synthetic SOP section 2')
run()
assert says('Obtain individual curves') and not says('Investigate method transfer')
# The first scenario is method remediation.
quote = next(w for w in app.text_input if w.label == 'Quote or historical record source')
for suffix, value in (('_cost_low', 10.), ('_cost_high', 20.)):
    next(w for w in app.number_input if w.key.endswith('method' + suffix)).set_value(value)
run()
assert not says('10.00–20.00 JPY')
app.text_input(key=quote.key).set_value('Synthetic quote 1')
run()
assert says('10.00–20.00 JPY')
widget('text_input', 'Review case ID (optional, non-confidential)').set_value('New case')
run()
assert says('Obtain the original Japanese method') and not says('10.00–20.00 JPY')
print('VCC entry-point checks passed: provenance, action changes, scope invalidation, and sourced ranges')
