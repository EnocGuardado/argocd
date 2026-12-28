"""Send traces of the agents' work with OpenTelemetry."""

import logging

from agent_framework.observability import configure_otel_providers
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.sampling import ALWAYS_OFF, ALWAYS_ON, ParentBased, Sampler


class SkipHealthChecks(Sampler):
    """Kubernetes calls /health every few seconds, and FastAPI traces every request."""

    def should_sample(self, parent_context, trace_id, name, kind=None, attributes=None, links=None, trace_state=None):
        skip = (attributes or {}).get("url.path") == "/health"
        return (ALWAYS_OFF if skip else ALWAYS_ON).should_sample(
            parent_context, trace_id, name, kind, attributes, links, trace_state
        )

    def get_description(self) -> str:
        return "SkipHealthChecks"


def configure_tracing() -> None:
    """Send traces to OTEL_EXPORTER_OTLP_TRACES_ENDPOINT, if it is set.

    Must run before serve(): DevUI installs a tracer without an exporter, and the first one installed wins.
    """
    configure_otel_providers(enable_sensitive_data=False)
    provider = trace.get_tracer_provider()
    if isinstance(provider, TracerProvider):
        # ParentBased also skips the steps inside a skipped request.
        provider.sampler = ParentBased(SkipHealthChecks())
    # DevUI never removes its trace collector after a message, so every later step logs this once per old message.
    logging.getLogger("opentelemetry.sdk.trace.export").addFilter(
        lambda record: "already shutdown" not in record.getMessage()
    )
