"""Optional, single-inference Vitryc diagnostics. Never a source of action evidence."""

from contextlib import ExitStack, contextmanager
from copy import deepcopy
from functools import partial
from hashlib import sha256
from math import isfinite, sqrt
from typing import Any, Iterator, Union, Optional


class _Observer:
    _result: Optional[dict[str, Any]] = None

    def report(self) -> dict:
        """Return only a complete, successfully closed observation."""
        if self._result is None:
            raise RuntimeError("No complete neural observation")
        return deepcopy(self._result)


def _check_tensor(torch, tensor):
    if (
        type(tensor) not in (torch.Tensor, torch.nn.Parameter)
        or tensor.is_nested
        or tensor.layout != torch.strided
        or tensor.device.type not in ("cpu", "cuda")
        or tensor.dtype not in (torch.float16, torch.bfloat16, torch.float32, torch.float64)
        or not tensor.numel()
    ):
        raise ValueError("Expected a nonempty dense floating-point CPU or CUDA tensor")


def _check_layer(torch, layer):
    if type(layer) is not torch.nn.Linear or layer.training:
        raise ValueError("Select only plain torch.nn.Linear layers in eval mode")
    rows, cols = layer.out_features, layer.in_features
    if not (1 <= rows <= 16_384 and 1 <= cols <= 16_384 and rows * cols <= 8_388_608):
        raise ValueError("Linear layer outside probe size limits")
    for param, shape in ((layer.weight, (rows, cols)), (layer.bias, (rows,))):
        if param is None and len(shape) == 1:
            continue
        _check_tensor(torch, param)
        if param.shape != shape or not param.is_contiguous():
            raise ValueError("Expected contiguous Linear parameters with declared dimensions")


def _parameter(torch, tensor, x=None):
    """Stream native bytes and compute either W @ x or the bias on CPU in float64."""
    digest = sha256()
    squares = 0.0
    rows = 262_144 // tensor.shape[-1]
    values = []
    for block in tensor.detach().split(rows):
        # Expose only a copy to NumPy; sharing can mark model storage non-resizable.
        cpu = block.to("cpu", copy=True, memory_format=torch.contiguous_format)
        digest.update(cpu.view(torch.uint8).numpy())
        wide = cpu.double()
        squares += wide.square().sum().item()
        values.append(wide if x is None else wide @ x)
    if not isfinite(squares):
        raise ValueError("Non-finite parameter norm")
    return {
        "shape": list(tensor.shape),
        "count": tensor.numel(),
        "dtype": str(tensor.dtype),
        "sha256": digest.hexdigest(),
        "l2": sqrt(squares),
    }, torch.cat(values)


def _measure(torch, layer, inputs, output):
    _check_layer(torch, layer)
    _check_tensor(torch, inputs)
    _check_tensor(torch, output)
    if (
        not 1 <= inputs.ndim <= 3
        or inputs.shape[-1] != layer.in_features
        or output.shape != (*inputs.shape[:-1], layer.out_features)
    ):
        raise ValueError("Expected Linear vectors, batches or batched sequences")

    # Index before copying: never flatten/materialize the batch or sequence.
    last = (-1,) * (inputs.ndim - 1)
    x = inputs.detach()[last].cpu().double()
    y = output.detach()[last].cpu().double()
    weight, reference = _parameter(torch, layer.weight, x)
    bias = None
    if layer.bias is not None:
        bias, offsets = _parameter(torch, layer.bias)
        reference += offsets
    residual = (reference - y).abs().max().item()
    rms = y.square().mean().sqrt().item()
    if not isfinite(residual) or not isfinite(rms):
        raise ValueError("Non-finite Linear observation")
    return {
        "weight": weight,
        "bias": bias,
        "output_shape": list(output.shape),
        "last_vector": {"output_rms": rms, "max_abs_residual": residual},
    }


@contextmanager
def probe(
    model: Any, *, layers: Union[list[str], tuple[str, ...]], first_only: bool = False
) -> Iterator[_Observer]:
    """Measure each selected Linear once; optionally skip later decoding calls."""
    if type(first_only) is not bool:
        raise ValueError("Expected a Boolean first_only")
    try:
        import torch
        import numpy  # noqa: F401 - required for the raw byte buffer used by hashlib
    except ImportError as exc:
        raise ImportError("The neural probe requires local PyTorch and NumPy") from exc

    if not isinstance(model, torch.nn.Module) or model.training:
        raise ValueError("Call model.eval() before probing")
    if not isinstance(layers, (list, tuple)) or not 1 <= len(layers) <= 8:
        raise ValueError("Select 1 to 8 explicit layer paths")
    selected: dict[str, Any] = {}
    for name in layers:
        if not isinstance(name, str) or not 1 <= len(name) <= 256 or not all(name.split(".")):
            raise ValueError("Invalid layer path")
        try:
            layer = model.get_submodule(name)
        except AttributeError as exc:
            raise ValueError(f"Unknown layer: {name}") from exc
        _check_layer(torch, layer)
        if layer in selected.values():
            raise ValueError("Duplicate Linear layer")
        selected[name] = layer

    observer = _Observer()
    records: dict[str, Any] = {}

    def capture(name, layer, args, kwargs, output):
        if name in records:
            if first_only and records[name] is not None:
                return
            records[name] = None
            raise RuntimeError(f"Repeated Linear call: {name}")
        records[name] = None  # A caught hook error must not produce a partial report.
        if model.training or not torch.is_inference_mode_enabled():
            raise RuntimeError("Expected eval and inference mode")
        inputs = args[0] if args else kwargs.get("input")
        records[name] = _measure(torch, layer, inputs, output)

    with torch.inference_mode(), ExitStack() as stack:
        for name, layer in selected.items():
            handle = layer.register_forward_hook(partial(capture, name), with_kwargs=True)
            stack.callback(handle.remove)
        yield observer
    if not all(records.get(name) for name in selected):
        raise RuntimeError("Incomplete Linear observation")
    observer._result = {"kind": "neural_diagnostics", "layers": records}
    if first_only:
        observer._result["sampling"] = "first invocation per selected layer"
