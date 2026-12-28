from pathlib import Path
PRECISION=Path("precision.txt").read_text().strip()
assert PRECISION in ["BF16","FP8"]
FP8=PRECISION=="FP8"
MODELS=["large","control"] if FP8 else ["large"]
SMALL="control" if FP8 else "baseline/qwen"
