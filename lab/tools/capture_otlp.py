"""Optional real SDK capture. Does not send telemetry. Writes a fresh JSON file to stdout.

Run in the project root using uv run --no-project --python 3.14 --with opentelemetry-sdk==1.46.2
--with opentelemetry-exporter-otlp-proto-common==1.46.2 python tools/capture_otlp.py
"""

from pathlib import Path
import sys
import json
from google.protobuf.json_format import MessageToDict
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

sys.path.insert(0, str(Path.cwd()))
from vitryc.integrations.coding import audit, example  # noqa: E402

provider = TracerProvider(resource=Resource({"service.name": "argus-local-trial"}))
exporter = InMemorySpanExporter()
provider.add_span_processor(SimpleSpanProcessor(exporter))
tracer = provider.get_tracer("argus-capture")
with tracer.start_as_current_span("review GX-55") as root:
    for mode in ("complete", "withheld"):
        with tracer.start_as_current_span("audit " + mode) as span:
            case = example()
            if mode == "withheld":
                case["receipts"] = []
            result = audit(case)
            span.set_attribute("argus.case", case["approval"]["task"])
            span.set_attribute("argus.head", case["claim"]["head"])
            span.set_attribute("argus.finding", result["status"])
            span.set_status(StatusCode.OK)
    root.set_status(StatusCode.OK)
# Protobuf JSON uses base64 for bytes. OTLP JSON specifically requires hex span/trace IDs.
raw = encode_spans(exporter.get_finished_spans())
doc = MessageToDict(raw, use_integers_for_enums=True)
for resource, r in zip(raw.resource_spans, doc["resourceSpans"]):
    for scope, s in zip(resource.scope_spans, r["scopeSpans"]):
        for span, o in zip(scope.spans, s["spans"]):
            o.update(traceId=span.trace_id.hex(), spanId=span.span_id.hex())
            if span.parent_span_id:
                o["parentSpanId"] = span.parent_span_id.hex()
print(json.dumps(doc, indent=2))
