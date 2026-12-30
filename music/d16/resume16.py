"""Keep CPU model and frame geometry unchanged. Reclaim this process only."""
import os,threading
os.environ.update(DNNL_PRIMITIVE_CACHE_CAPACITY='1',ONEDNN_PRIMITIVE_CACHE_CAPACITY='1')
from infer16 import old,stems
def release():
    while not stop.wait(.65):
        if old.free()<3.85:
            old.ctypes.windll.kernel32.K32EmptyWorkingSet(old.ctypes.c_void_p(-1))
if __name__=='__main__':
    stop=threading.Event()
    threading.Thread(target=release,daemon=True).start()
    try: stems()
    finally: stop.set()
