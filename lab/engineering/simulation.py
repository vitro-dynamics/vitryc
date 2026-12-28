"""Generate evidence, including intentional failures. No real calls or money."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

if __package__:
    from .simulated_events import PROVIDERS, SCENES, envelope, simulate
else:
    from simulated_events import PROVIDERS, SCENES, envelope, simulate


class Request(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    provider: Literal['anthropic','openai','gemini'] = 'anthropic'
    scenario: str = 'denied'
    invoice: str = Field(default='INV-0125', pattern=r'^INV-[0-9]{4}$')
    cents: int = Field(default=4723, ge=1, le=999999)
