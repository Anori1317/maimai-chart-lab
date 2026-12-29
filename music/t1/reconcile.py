"""T1 post-lock audit correction. Do not edit the frozen trainer, policy or scorer."""
import csv
from collections import Counter
import experiment as ex
import reporting


def reconcile():
    def rows(path):
        with path.open(encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    a1=ex.WORK/"a1-final/runs.csv"
    a3=ex.WORK.parent/"outputs/A3-1-短串补音/groups.csv"
    def key(r):
        return r["id"],int(r["slot"]),round(float(r["start"]),6)
    hist={key(r):r for r in rows(a3)}
    prior=rows(a1)
    assert len(hist)==len(prior)==2422
    universe=set()
    expected=set()
    excluded=[]
    counts=Counter()
    for z in prior:
        k=z["id"],int(z["slot"]),float(z["start_s"])
        r=hist[k]
        assert z["gap_extra"]==r["old_gap"] and int(r["old"])==int(z["state"]=="passed")
        m=sum(int(z[x]) for x in ("miss_first","miss_mid","miss_last"))
        eligible=(z["band"]=="other" and m>0 and int(z["weak"])==m and
                  z["inner_unmatched"]=="0" and z["gap_extra"]=="0")
        if eligible:
            counts[r["diagnosis"]]+=1
        if m==1 and z["miss_mid"]=="1" and r["diagnosis"]=="not_proposed":
            universe.add(k)
            if eligible:
                expected.add(k)
            else:
                assert z["inner_unmatched"]=="1"
                excluded.append(dict(id=k[0],slot=k[1],start_s=k[2],inner_unmatched=1))
    assert counts=={"not_proposed":506,"ranking_or_cut":145,"assignment_or_conflict":2}
    assert (len(universe),len(expected),len(excluded))==(206,203,3)
    original=reporting.chart

    def audited(r,policies,scores):
        items,missing=original(r,policies,scores)
        sid=r["id"],r["slot"]
        assert {key(z) for z in missing}=={k for k in universe if k[:2]==sid}
        # Only this list changes. No filtering of the 8882 candidates or 2422 scored groups.
        return items,[z for z in missing if key(z) in expected]

    ex.DEST.mkdir(exist_ok=True)
    audit=ex.RUN/"a1-reconciliation.json"
    check=dict(hashes=ex.fingerprints(ex.WORK.parent,[a1,a3,ex.WORK/"a3-1/check_delivery.py",
                   ex.HERE/"reconcile.py"]),history=counts,excluded=excluded)
    if audit.exists():
        assert ex.read(audit)==check
    else:
        ex.dump(audit,check)
    reporting.chart=audited
    reporting.DEST=ex.DEST/"verified"
    ex.main("score")


if __name__=="__main__":
    reconcile()
