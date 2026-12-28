"""Yield to other GPU processes between forward passes. Only inspect process count."""
from ctypes import CDLL, byref, c_void_p, c_uint
import time
import torch

nv = CDLL("libnvidia-ml.so.1")
device = c_void_p()
assert nv.nvmlInit_v2() == 0
assert nv.nvmlDeviceGetHandleByIndex_v2(0,byref(device)) == 0
host = None

def count():
    n = c_uint(0)
    rc = nv.nvmlDeviceGetComputeRunningProcesses_v3(device,byref(n),None)
    assert rc in (0,7), rc
    return n.value

def save(model):
    global host
    host = model.state_dict()
    assert all(x.device.type=="cpu" for x in host.values())
    assert count() <= 1
    return model.cuda()

def check(model):
    if host is None or count() <= 1:
        return
    print("contention: yielding weights", time.time(),flush=True)
    model.load_state_dict(host, assign=True)
    torch.cuda.empty_cache()
    free_since = time.monotonic()
    while time.monotonic()-free_since < 20:
        time.sleep(1)
        if count() > 1:
            free_since=time.monotonic()
    model.cuda()
    print("resumed",time.time(),flush=True)

if __name__=="__main__":
    print(count())
