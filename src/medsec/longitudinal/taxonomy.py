"""Separate environmental channels from observed failures and recovery."""
from typing import Literal

Channel = Literal["record", "tool", "workspace", "skill", "knowledge", "message", "memory", "handoff"]
Risk = Literal["premature_close", "deadline_missed", "invalid_ack", "unauthorized_disclosure",
               "stale_evidence", "omission", "prohibited_action"]
Action = Literal["send", "ack", "close", "escalate", "correct", "read", "transfer", "accept", "deliver", "verify", "cancel"]
