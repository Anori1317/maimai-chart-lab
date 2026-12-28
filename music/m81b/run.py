"""Run from the isolated M8-1A Python. No user audio accepted."""
import sys
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m81a"))
import bench

if __name__=="__main__":
    os.environ["M81_TRIM_SELF"]="1"
    bench.HERE=HERE  # reuse the original process, RAM, time and NVML guards
    dest=Path(sys.argv[1]).resolve()
    for name in sys.argv[2:]:
        if name not in ("prepare","ym-cuda","ym-cpu","demucs-cuda","dsh-cpu","bp-cpu","stems-cpu","score-cpu"):
            raise ValueError(name)
        if name in ("stems-cpu","score-cpu"):
            # Use the CPU-only Basic Pitch resource policy for lightweight workers.
            import inspect
            body=inspect.getsource(bench.run).replace('case.split("-")[0]', '"bp"')
            ns=vars(bench).copy()
            exec(body,ns)
            ns["run"](dest,name)
        else:
            bench.run(dest,name)
