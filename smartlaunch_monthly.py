"""Avaliação mensal experimental de modelos, sem dados empresariais persistidos."""
import numpy as np
import pandas as pd

CANDIDATES=("MEA-P","MEA","Oficial","Naive")

def evaluate_models(product, close, blocks, forecast_fn, known_fn):
    """Validação rolante por origem/mês-alvo, incluindo PRÉ-LANÇAMENTO.

    Alinha MEA, MEA-P e Oficial nos mesmos pares de teste, como a Tabela 4.2.
    Naive permanece disponível apenas como comparação complementar: exige
    vendas próprias e NÃO pode excluir as previsões antes do lançamento.
    A seleção completa de 23 métodos continua sendo a do notebook do TCC.
    """
    from smartlaunch_core import SHEETS, ANALOG
    pv=blocks[SHEETS[product]]["PV"]
    actual=known_fn(pv,close)
    if actual.empty:
        return pd.DataFrame(), pd.DataFrame(), None
    primary=("MEA-P","MEA","Oficial") if ANALOG.get(product) else ("Oficial",)
    predictions={}
    for origin in sorted(pv.index):
        if origin >= close or origin+1 not in pv.index:
            continue
        targets=[origin+h for h in (1,2,3)
                 if origin+h in actual.index and actual[origin+h]>0]
        if not targets:
            continue
        for model in CANDIDATES:
            if model in ("MEA","MEA-P") and not ANALOG.get(product):
                continue
            try:
                vals=forecast_fn(product,targets,origin,blocks,model=model)
            except (ValueError,KeyError,IndexError,TypeError):
                continue
            for target,value in zip(targets,vals):
                if np.isfinite(value):
                    predictions[(origin,target,model)]=float(value)
    # Pares comuns só entre candidatos que podem prever antes da venda.
    # Não incluir Naive nesta interseção: isso apagaria o pré-lançamento.
    pairs=sorted({(o,t) for o,t,m in predictions
                  if all((o,t,model) in predictions for model in primary)})
    rows=[]
    for origin,target in pairs:
        actual_value=float(actual[target])
        for model in primary:
            predicted=predictions[(origin,target,model)]
            rows.append(dict(Origem=str(origin),Alvo=str(target),
                             Horizonte=(target-origin).n,Modelo=model,
                             Real=actual_value,Previsto=predicted,
                             Erro=actual_value-predicted,
                             APE=100*abs(actual_value-predicted)/actual_value))
    # Naive exibido apenas nos pares onde há previsão, com sua amostra própria.
    for origin,target in pairs:
        if (origin,target,"Naive") not in predictions:
            continue
        actual_value=float(actual[target])
        predicted=predictions[(origin,target,"Naive")]
        rows.append(dict(Origem=str(origin),Alvo=str(target),
                         Horizonte=(target-origin).n,Modelo="Naive",
                         Real=actual_value,Previsto=predicted,
                         Erro=actual_value-predicted,
                         APE=100*abs(actual_value-predicted)/actual_value))
    detail=pd.DataFrame(rows)
    if detail.empty:
        return detail,pd.DataFrame(),None
    ranking=[]
    for model,g in detail.groupby("Modelo",sort=False):
        errors=g["Erro"].to_numpy(float)
        comparable=model in primary and len(g)==len(pairs)
        ranking.append({"Modelo":model,
                        "MAPE (%)":round(float(g["APE"].mean()),2),
                        "MAE":round(float(np.abs(errors).mean()),1),
                        "RMSE":round(float(np.sqrt(np.mean(errors**2))),1),
                        "Viés (un.)":round(float(errors.mean()),1),
                        "Previsões":len(g),"Fechamentos":g["Origem"].nunique(),
                        "Meses-alvo":g["Alvo"].nunique(),
                        "Elegível":comparable and len(g)>=3 and g["Origem"].nunique()>=2})
    ranking=pd.DataFrame(ranking).sort_values(["Elegível","MAPE (%)"],
                                                 ascending=[False,True]).reset_index(drop=True)
    eligible=ranking[ranking["Elegível"]]
    winner=str(eligible.iloc[0]["Modelo"]) if not eligible.empty else None
    return detail,ranking,winner


def monthly_alert_rows(result, limit=180, threshold=.20, warning=.025):
    """Distingue avisos (>2,5%) de alertas (>20%) na janela crítica."""
    excess=(result["cov"]>=limit).mean(axis=0)
    shortage=(result["lost"]>0).mean(axis=0)
    evaluated=np.asarray(result.get("evaluated",np.ones(len(excess),bool)),dtype=bool)
    rows=[]
    for j,month in enumerate(result["months"]):
        window=bool(result["active"][j])
        excess_valid=bool(evaluated[j])
        e=float(excess[j]) if excess_valid else None
        r=float(shortage[j])
        rows.append({
            "Mês":str(month),"Excesso (%)":round(e*100,1) if e is not None else None,
            "Ruptura (%)":round(r*100,1),
            "Janela crítica":window,
            "Alerta excesso":bool(window and e is not None and e>threshold),
            "Alerta ruptura":bool(window and r>threshold),
            "Aviso excesso":bool(window and e is not None and warning<e<=threshold),
            "Aviso ruptura":bool(window and warning<r<=threshold),
        })
    return pd.DataFrame(rows)
