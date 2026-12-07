#!/usr/bin/env python3
from __future__ import annotations

from platform_app import build_app

if __name__ == "__main__":
    cdk_app = build_app()
    cdk_app.synth()
