"""Price provider adapters and their registry."""

from __future__ import annotations

from .aws import AWS
from .azure import Azure
from .base import FetchContext, Provider, ProviderError
from .gcp import GCP
from .lambda_ import Lambda
from .oci import OCI
from .runpod import RunPod
from .vast import Vast

# Order is the order shown to users. Keyless providers first.
PROVIDERS: tuple[Provider, ...] = (Azure(), OCI(), Vast(), RunPod(), Lambda(), GCP(), AWS())

__all__ = ["PROVIDERS", "FetchContext", "Provider", "ProviderError"]
