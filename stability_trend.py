"""Separate-batch stability trend, without regulatory approval or extrapolation."""
import csv
import io
import math
import numpy as np
from scipy.stats import t
from scipy.optimize import brentq

SOURCE = "https://database.ich.org/sites/default/files/ICH_Q1_Step4_FinalGuideline_2026_1711.pdf#page=97"
PB = "batch,month,value"
DEMO = PB + "\n" + "\n".join(
    f"{batch},{month},{v}" for batch, values in {
        "DEMO-A": (.08,.11,.15,.20,.22,.32,.40),
        "DEMO-B": (.10,.14,.16,.23,.27,.36,.47),
        "DEMO-C": (.09,.13,.17,.21,.24,.31,.41),
    }.items() for month, v in zip((0,3,6,9,12,18,24), values)
)

def parse(text):
    rd = csv.DictReader(io.StringIO(text.strip().lstrip("\ufeff")))
    if rd.fieldnames != PB.split(","):
        raise ValueError("CSV 헤더 / CSV header: " + PB)
    groups = {}
    for n, row in enumerate(rd, 2):
        try:
            b = row["batch"].strip()
            m, y = float(row["month"]), float(row["value"])
            if None in row or not b or not math.isfinite(m) or not math.isfinite(y) or not 0 <= m <= 240 or not 0 <= y <= 1e6:
                raise ValueError
        except (ValueError, TypeError, AttributeError):
            raise ValueError(f"행 / Row {n}: 배치, 월, 숫자·단위 확인 / Check batch, month and numeric value.") from None
        group = groups.setdefault(b, {})
        if m in group or n > 1001:
            raise ValueError(f"행 / Row {n}: 중복 배치·시점 또는 최대 1,000행 / Duplicate batch/time or 1,000-row cap.")
        group[m] = y
    if not groups or len(groups) > 15 or any(len(v) < 4 or 0 not in v for v in groups.values()):
        raise ValueError("배치당 0개월 포함 4개 이상 고유 시점, 최대 15배치 / 4+ distinct times per batch including month 0, at most 15 batches.")
    return {b: np.array(sorted(v.items()), dtype=float).T for b, v in groups.items()}

def linear(x, y, direction):
    n, xb = len(x), np.mean(x)
    xx = np.sum((x-xb)**2)
    slope = np.dot(x-xb, y-y.mean())/xx
    intercept = y.mean()-slope*xb
    residual = y-(intercept+slope*x)
    ss = np.dot(residual,residual)
    tv = t.ppf(.95,n-2)
    def bound(z):
        return intercept+slope*z+direction*tv*np.sqrt(ss/(n-2)*(1/n+(z-xb)**2/xx))
    slope_se = np.sqrt(ss / ((n-2)*xx))
    p_value = float(2*t.sf(abs(slope/slope_se),n-2)) if slope_se > 0 else None
    total = np.sum((y-y.mean())**2)
    return dict(intercept=intercept,slope=slope,bound=bound,residual=residual,p_value=p_value,r2=(1-ss/total) if total else None)

def study(groups, limit, direction=1):
    if direction not in (-1,1) or not math.isfinite(limit) or limit <= 0:
        raise ValueError("기준 확인 / Check limit.")
    horizon = min(float(x.max()) for x,y in groups.values())
    studies = {}
    for b,(x,y) in groups.items():
        fit=linear(x,y,direction)
        # Signed distance is convex (linear + positive standard-error function).
        # If it starts inside, the first crossing, if any, is bracketed by the endpoint.
        def risk(z): return direction*(fit["bound"](z)-limit)
        cross = 0.0 if risk(0)>=0 else (float(brentq(risk,0,horizon)) if risk(horizon)>=0 else None)
        direct = [float(m) for m,v in zip(x,y) if direction*(v-limit)>0]
        studies[b] = {**fit,"crossing":cross,"observed_oos":min(direct,default=None)}
    crossings=[(f["crossing"],b) for b,f in studies.items() if f["crossing"] is not None]
    observed=[(f["observed_oos"],b) for b,f in studies.items() if f["observed_oos"] is not None]
    return horizon,studies,min(crossings,default=None),min(observed,default=None)

def model(name,x,y):
    if name == "OLS":
        f=linear(x,y,1)
        return lambda z:f["intercept"]+f["slope"]*np.asarray(z)
    if name == "Ridge (quadratic)":
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import PolynomialFeatures, StandardScaler
        from sklearn.linear_model import Ridge
        reg=make_pipeline(PolynomialFeatures(2,include_bias=False),StandardScaler(),Ridge(alpha=.4))
    elif name == "Random Forest":
        from sklearn.ensemble import RandomForestRegressor
        reg=RandomForestRegressor(n_estimators=40,max_depth=3,min_samples_leaf=2,random_state=22,n_jobs=1)
    else:
        raise ValueError("Unknown model.")
    reg.fit(x.reshape(-1,1),y)
    return lambda z:reg.predict(np.asarray(z).reshape(-1,1))

def compare(x,y,names):
    """Score up to the last 12 timepoints, training on all earlier observations."""
    if len(x)<6:
        return []
    out=[]
    start=max(4,len(x)-12)
    for name in names:
        p=np.array([model(name,x[:i],y[:i])([x[i]])[0] for i in range(start,len(x))])
        err=p-y[start:]
        out.append({"Model":name,"MAE":float(np.abs(err).mean()),"RMSE":float(np.sqrt(np.mean(err**2))),"n":len(err)})
    return out
