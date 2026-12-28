"""Reopen artifacts, validate the technical contract and write a local summary."""
import argparse
from itertools import combinations
import json
from pathlib import Path

import numpy as np
from bench import CASES, G, digest, save


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(p):
    return json.loads(p.read_bytes())


def duplicate_pairs(rows, adjacent=False):
    # Only a diagnostic. Reattacks and unisons are not automatically deleted.
    return sum(p == q and abs(t-u) <= .025 and (not adjacent or abs(i-j) == 1)
               for (i,p,t),(j,q,u) in combinations(rows, 2))


def map_bp(events, official, physical):
    require(np.all(np.diff(official)>0), "nonmonotonic decoder axis")
    mapped = []
    for e in events:
        t = [e["start_s"], e["end_s"]]
        a,b = np.searchsorted(official,t)
        require(b < len(official) and a < b and np.array_equal(official[[a,b]],t), "off-frame event")
        mapped.append(dict(id=e["id"], start_frame=int(a), end_frame=int(b),
                           sample_start_s=float(physical[a]), sample_end_s=float(physical[b])))
    return mapped


def probes(markers, events):
    # List actual onset times by test region; not an F-score or a matching oracle.
    out = {}
    for kind in sorted(set(m["kind"] for m in markers)):
        target = [m for m in markers if m["kind"] == kind]
        hits = sorted((e["start_s"], e["pitch"], e["end_s"]) for e in events
                      if any(m["pitch"] == e["pitch"] and m["start"]-.1 <= e["start_s"] < m["end"]+.1
                             for m in target))
        out[kind] = dict(expected=len(target), observed=hits)
    return out


def inspect(folder, case, clock, markers):
    d = folder/case
    r, m = read(d/"resources.json"), read(d/"metrics.json")
    require(r["exit_code"] == 0 and not r["stop"] and r["min_free"] >= 3*G and r["peak_gpu"] <= 7*G, case)
    for name,h in m["files"].items():
        require(digest(d/name) == h, case+"/"+name)
    doc = read(d/"events.json")
    events = doc["events"]
    require(doc["schema"] == "m81a.v1" and doc["input_sha256"] == clock["probe_sha"]
            and doc["model"]+"-"+doc["device"] == case and len(events) == m["count"], case)
    for i,e in enumerate(events):
        require(e["id"] == i and 0 <= e["pitch"] < 128 and e["start_s"] >= 0
                and e["confidence"] is None and e["velocity"] is None and e["role"] is None, case)
        if not e["is_drum"]:
            require(e["end_s"] > e["start_s"] and
                    abs(e["duration_s"] + e["start_s"] - e["end_s"]) < 1e-8, case)
    trials = read(d/"trials.json")
    require(len(trials) == len(m["trial_seconds"]) == 3 and events == trials[0] and
            m["stable_events"] == (trials == [events]*3), "trial log")
    with np.load(d/"features.npz",allow_pickle=False) as data:
        a = dict(data)
    require({k:list(v.shape) for k,v in a.items()} == m["arrays"], "shape")
    for k,v in a.items():
        require(np.isfinite(v).all() or (case=="dsh-cpu" and k=="smooth" and not np.isinf(v).any()), k)
    result = dict(startup=m["startup"], first=m["trial_seconds"][0], warm=m["warm_s"], rtf=m["rtf"],
                  rss_mib=r["peak_rss"]/2**20, gpu_mib=r["peak_gpu"]/2**20, min_free_gib=r["min_free"]/G,
                  events=len(events), stable=m["stable_events"],
                  arrays_equal=all(v==0 for row in m["array_deltas"] for v in row.values()),
                  duplicate_pairs=duplicate_pairs([(0,e["pitch"],e["start_s"]) for e in events]))
    if case.startswith(("bp-", "ym-")):
        windows = read(d/"windows.json")
        result["probes"] = probes(markers,events)
        if case.startswith("bp-"):
            require(m["nodes"][m["providers"][0]] > 0, "no EP execution")
            n = m["frames_per_core"]
            idx = np.arange(len(a["time_s"]))
            samples = (idx//n)*m["hop_samples"]+(idx%n)*256
            np.testing.assert_array_equal(a["sample_axis_s"],samples/22050)
            require(len(windows)==m["n_windows"]==len(a["raw_onset"]), "BP windows")
            for k in ("note","onset","contour"):
                raw = a["raw_"+k]
                core = raw[:,15:-15,:].reshape(-1,raw.shape[-1])
                np.testing.assert_array_equal(core[:len(idx)],a[k])
            mapped = map_bp(events,a["time_s"],a["sample_axis_s"])
            save(folder/(case+"-axis.json"),mapped)
            result["axis_ms"] = float(abs(a["time_s"]-a["sample_axis_s"]).max()*1000)
            result["axis_tail_ms"] = float((a["time_s"][-1]-a["sample_axis_s"][-1])*1000)
            result["variants"] = {k:len(v) for k,v in read(d/"variants.json").items()}
            require(result["variants"]==m["variants"], "variants")
            peaks = []
            for mark in markers:
                if mark["kind"] != "repeat":
                    continue
                ix = np.flatnonzero(abs(a["time_s"] - mark["start"]) < .033)
                column = a["onset"][:,mark["pitch"]-21]
                j = ix[np.argmax(column[ix])]
                peaks.append(dict(target_s=mark["start"], peak_s=float(a["time_s"][j]),
                                  activation=float(column[j])))
            result["repeat_peaks"] = peaks
            result["repeat_without_length_filter"] = probes(
                markers, read(d/"variants.json")["short_filter_off"])["repeat"]
            raw_notes = [(w["window"],e["pitch"],w["origin_s"]+e["start_s"])
                         for w in windows for e in w["events_local"]]
        else:
            require(m["keys"]==655 and not m["missing"] and not m["extra"] and
                    m["device_actual"].split(":")[0]==m["device"], "checkpoint")
            require(len(windows)==13*len(a) and len(read(d/"before_mix.json"))==m["per_channel_notes"],
                    "YM segments")
            raw_notes = [(w["block"],e["pitch"],e["time_s"]) for w in windows for e in w["events"] if e["on"]]
            result["errors"] = m["errors"]
            result["origin_round_ms"] = max(abs(round(w["origin_s"]*100)*10-w["origin_s"]*1000)
                                            for w in windows)
        result.update(local_onsets=len(raw_notes),adjacent_pairs=duplicate_pairs(raw_notes,True))
    return result, events, a


def audit(folder, cases):
    clock = read(folder/"clock.json")
    markers = read(folder/"markers.json")
    require(digest(folder/"probe.wav")==clock["probe_sha"] and digest(folder/"clock.wav")==clock["clock_sha"],
            "signal checksum")
    for m in markers:
        require(abs(m["sample"]/48000-m["start"])<=.001, "marker")
    for hz in (16000,22050,44100):
        r = clock["errors"][str(hz)]
        err = 1000*(np.array(r["indices"])/hz-np.array(clock["indices"])/48000)
        require(r["samples"]==hz*96 and abs(err).max()<=1 and clock["errors"]["roundtrip_ms"]<=1, "clock")
        np.testing.assert_allclose(err,r["errors_ms"],atol=1e-9)
    report = {"cases":{}, "cross_device":{}, "clock":clock}
    cache = {}
    for case in cases:
        result,events,a = inspect(folder,case,clock,markers)
        report["cases"][case] = result
        print(case, {k:v for k,v in result.items() if k not in ("probes","repeat_peaks","repeat_without_length_filter")})
        prefix = case.split("-")[0]
        if prefix in cache:
            ref,arrays = cache.pop(prefix)
            def structure(es):
                return [{k:v for k,v in e.items() if k!="activation"} for e in es]
            diffs = {}
            for k in a.keys() | arrays.keys():
                if k not in arrays or k not in a or a[k].shape!=arrays[k].shape:
                    diffs[k] = None
                else:
                    diffs[k] = float(abs(a[k].astype(float)-arrays[k].astype(float)).max(initial=0))
            report["cross_device"][prefix] = dict(same_structure=structure(ref)==structure(events),
                                                    same_events=ref==events, max_abs=diffs)
        else:
            cache[prefix] = events,a
    print(report["cross_device"])
    save(folder/("summary.json" if set(cases)==set(CASES) else "partial.json"),report)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("out",type=Path)
    cli.add_argument("--cases",nargs="+",choices=CASES,default=CASES)
    args=cli.parse_args()
    audit(args.out,args.cases)
