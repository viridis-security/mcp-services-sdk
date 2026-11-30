"""
Viridis MCP Client SDK (Python)

Open-source (Apache-2.0). Hosted endpoint at https://mcp.viridis-security.com.
Source: https://github.com/viridis-security/mcp-services-sdk

Theorem statuses (derived / conditional / stub / conjecture) are listed in
the claims registry shipped with this package (viridis_mcp_client/ib_claims.json;
https://github.com/viridis-security/mcp-services-sdk/blob/main/sdk/python/viridis_mcp_client/ib_claims.json).
"""

from viridis_mcp_client.client import ViridisMCP, AsyncViridisMCP, ViridisMCPError
from viridis_mcp_client.types import (
    InjectionDetectInput,
    InjectionDetectResult,
    CanonScanInput,
    CanonScanResult,
    MaxwellChallengeInput,
    MaxwellChallengeResult,
)

__version__ = "0.1.0"
__all__ = [
    "ViridisMCP",
    "AsyncViridisMCP",
    "ViridisMCPError",
    "InjectionDetectInput",
    "InjectionDetectResult",
    "CanonScanInput",
    "CanonScanResult",
    "MaxwellChallengeInput",
    "MaxwellChallengeResult",
]
