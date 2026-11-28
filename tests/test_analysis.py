"""Tests for the pieces of src/analysis.py that carry the results.

The important ones pin the effect calculation against independent references:
a hand-checkable example, Pearson's chi-square (which must agree with the
two-proportion z-test), and Holm adjustment on known values.
"""
import numpy as np
import pandas as pd
import pytest
from scipy.stats import chi2_contingency, chisquare
from statsmodels.stats.multitest import multipletests
from src.analysis import (binary_effect, validate, bootstrap_difference,
                          primary_effects, head_to_head, run_sql)

def make_frame():
    """Smallest frame that passes validate(): one row per arm."""
    return pd.DataFrame(dict(recency=[1]*3,history_segment=['1) $0 - $100']*3,history=[10]*3,mens=[1]*3,womens=[0]*3,zip_code=['Urban']*3,newbie=[0]*3,channel=['Web']*3,segment=['No E-Mail','Mens E-Mail','Womens E-Mail'],visit=[0]*3,conversion=[0]*3,spend=[0]*3))

def test_known_effect_and_symmetry():
    a=binary_effect(30,1000,10,1000); b=binary_effect(10,1000,30,1000)
    assert a['effect']==pytest.approx(.02)
    assert a['relative_lift']==pytest.approx(2)
    assert a['p_value']==pytest.approx(b['p_value'])
    assert a['ci_low']==pytest.approx(-b['ci_high'])
    assert a['family_ci_low']<a['ci_low']<a['ci_high']<a['family_ci_high']

def test_independent_chisquare_check():
    _,p,_,_=chi2_contingency([[30,970],[10,990]],correction=False)
    assert binary_effect(30,1000,10,1000)['p_value']==pytest.approx(p)

def test_null_and_boundaries():
    assert binary_effect(10,1000,10,1000)['p_value']==1
    assert binary_effect(0,10,0,10)['p_value']==1
    with pytest.raises(ValueError): binary_effect(11,10,1,10)

def test_missing_rejected():
    d=make_frame(); d.loc[0,'history']=np.nan
    with pytest.raises(ValueError): validate(d)

def test_duplicates_retained():
    d=pd.concat([make_frame(),make_frame()],ignore_index=True)
    assert len(validate(d))==6

def test_invalid_outcome_rejected():
    d=make_frame();d.loc[0,'conversion']=1
    with pytest.raises(ValueError): validate(d)

def test_bootstrap_constant_and_deterministic():
    assert np.allclose(bootstrap_difference(np.ones(10),np.zeros(10)),[1,1])
    a=np.arange(10); b=np.arange(8)
    assert np.array_equal(bootstrap_difference(a,b,reps=100),bootstrap_difference(a,b,reps=100))

def test_holm_reference():
    assert np.allclose(multipletests([.01,.04],method='holm')[1],[.02,.04])

def synthetic_experiment():
    """Valid frame with known conversions: control 2/10, Mens 5/10, Womens 3/12."""
    rows=[]
    for arm,n,conv in [('No E-Mail',10,2),('Mens E-Mail',10,5),('Womens E-Mail',12,3)]:
        for i in range(n):
            c=int(i<conv)
            rows.append(dict(recency=1,history_segment='1) $0 - $100',history=10.0,mens=1,womens=0,zip_code='Urban',newbie=0,channel='Web',segment=arm,visit=c,conversion=c,spend=20.0*c))
    return pd.DataFrame(rows)

def test_sql_lift_matches_python():
    d=synthetic_experiment()
    lift=run_sql(d,'lift.sql').set_index('segment')
    py=primary_effects(d).set_index('arm')
    for arm in ['Mens E-Mail','Womens E-Mail']:
        assert lift.loc[arm,'abs_lift']==pytest.approx(py.loc[arm,'effect'])
        assert lift.loc[arm,'relative_lift']==pytest.approx(py.loc[arm,'relative_lift'])
    assert lift.loc['No E-Mail','abs_lift']==pytest.approx(0)
    counts=d.segment.value_counts()
    assert lift.srm_chisq_component.sum()==pytest.approx(chisquare(counts)[0])

def test_head_to_head_direction_and_holm():
    d=synthetic_experiment()
    h=head_to_head(d,primary_effects(d)).iloc[0]
    assert h['effect']==pytest.approx(5/10-3/12)
    assert h['p_value']<=h['p_holm_all_three']<=1
