"""FP8 operator availability and time sizing only, no models, queries or experimental responses."""
from transformers.integrations.finegrained_fp8 import FP8Linear
import torch, time
@torch.inference_mode()
def test():
    for label,h,ff,n in [("14B",5120,17408,40),("4B",2560,9728,36)]:
        for m in [32,32*220]:
            total = 0
            for d,k,num in [(h,h,2),(h,1024,2),(h,ff,2),(ff,h,1)]:
                mat=FP8Linear(d,k,device="cuda",block_size=(128,128))
                mat.weight.fill_(0.5)
                mat.weight_scale_inv.fill_(0.002)
                x=torch.full((m,d),0.01,device="cuda",dtype=torch.bfloat16)
                y=mat(x)
                assert torch.isfinite(y).all()
                torch.cuda.synchronize()
                start=time.monotonic()
                for _ in range(10):
                    y=mat(x)
                torch.cuda.synchronize()
                total+=num*n*(time.monotonic()-start)/10
                del mat,x,y
            print(label,m,"operator seconds/forward (rough)",round(total,4))
test()
