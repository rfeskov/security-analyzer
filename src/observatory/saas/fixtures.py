from __future__ import annotations

import hashlib

TEST_TOKENS = {
    "tenant-a": "test-token-a",
    "tenant-b": "test-token-b",
}

PLANS = {
    "community": {"analysis_limit": 2},
    "team": {"analysis_limit": 5},
}

TENANTS = {
    "tenant-a": {"name": "Northwind Retail", "plan_code": "community"},
    "tenant-b": {"name": "Contoso Consulting", "plan_code": "team"},
}

SYNTHETIC_ADVISORIES = {
    ("demo-vulnerable", "2.0.0"): ["SYNTH-DEMO-0001"],
    ("demo-root-vulnerable", "1.0.0"): ["SYNTH-DEMO-0002"],
}


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def sample_manifest() -> dict:
    return {
        "nodes": [
            {"name": "demo-shop", "version": "1.0.0"},
            {"name": "demo-safe", "version": "1.0.0"},
            {"name": "demo-vulnerable", "version": "2.0.0"},
        ],
        "edges": [
            {"from_node": 0, "to_node": 1, "requirement": "==1.0.0"},
            {"from_node": 1, "to_node": 2, "requirement": "==2.0.0"},
        ],
    }
