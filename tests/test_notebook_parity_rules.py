"""Testes sem dados da L'Oréal: regras críticas de equivalência do notebook."""
import numpy as np
import pandas as pd
from smartlaunch_core import launch_month_at_close, analog_log_errors
from smartlaunch_monthly import evaluate_models

P = lambda s: pd.Period(s, freq="M")

def make_pv(sales, revision_forecasts=None):
    """Histórico triangular: venda realizada m registrada na revisão m+1."""
    start=P("2025-01")
    end=P("2026-04")
    months=pd.period_range(start,end,freq="M")
    x=pd.DataFrame(np.nan,index=months,columns=months)
    for month,value in sales.items():
        m=P(month)
        if m+1 in x.index:
            x.loc[m+1,m]=float(value)
    for r,values in (revision_forecasts or {}).items():
        for m,value in values.items():
            x.loc[P(r),P(m)]=value
    return x

# A venda futura de dezembro não pode definir o mês de vida em novembro.
p1=make_pv({"2025-12":150,"2026-01":140,"2026-02":135},
           {"2025-12":{"2025-12":120,"2026-01":110,"2026-02":105}})
blocks={"PRODUTO 1":{"PV":p1}}
assert launch_month_at_close("P1",P("2025-11"),blocks)==P("2025-12")
assert launch_month_at_close("P1",P("2025-12"),blocks)==P("2025-12")

# Erros pré-lançamento: benchmarks avaliados contra os outros, em log10.
a=make_pv({str(m):100+5*i for i,m in enumerate(pd.period_range(P("2025-01"),P("2025-10"),freq="M"))})
b=make_pv({str(m):200+3*i for i,m in enumerate(pd.period_range(P("2025-01"),P("2025-10"),freq="M"))})
blocks.update({"BENCH A_1":{"PV":a},"BENCH B_1":{"PV":b}})
errors=analog_log_errors("P1",P("2025-11"),blocks)
assert len(errors)==16,len(errors)
assert np.all(np.isfinite(errors))
assert float(errors.std(ddof=1))>0

# Comparação temporal mantém origens antes da primeira venda, mesmo sem Naive.
actual=pd.Series({P("2025-12"):150.0,P("2026-01"):140.0,P("2026-02"):135.0})
def known_fn(pv,c):
    return actual[actual.index<=c]
def forecast_fn(product,targets,origin,blocks,model):
    if model=="Naive" and origin < P("2025-12"):
        raise ValueError("Sem venda própria")
    return np.array([110.0 if model=="MEA" else 120.0 if model=="MEA-P" else 130.0
                     for _ in targets])
details,ranking,winner=evaluate_models("P1",P("2026-03"),blocks,forecast_fn,known_fn)
assert not details.empty
assert ((details["Origem"]=="2025-11") & (details["Modelo"]=="MEA-P")).any()
assert not ((details["Origem"]=="2025-11") & (details["Modelo"]=="Naive")).any()
assert ranking.loc[ranking["Modelo"]=="Naive","Elegível"].eq(False).all()
assert winner in ("MEA","MEA-P","Oficial")
print("NOTEBOOK PARITY RULES PASS: mês de vida, erros de análogos e MAPE pré-lançamento")
