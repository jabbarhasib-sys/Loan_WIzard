"""Guided liveness challenge.

The challenge generator is real: unpredictable steps, single use, short expiry.
The *checker* in this slice is simulated: it confirms the guided steps were
reported in order and does not analyse any video. A computer-vision checker
replaces it later by implementing ``LivenessChecker``.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Literal, Protocol

from loan_wizard.schemas import LivenessChallenge, LivenessStatus, LivenessStep

STEP_COUNT = 3
CHALLENGE_TTL = timedelta(seconds=90)


def new_challenge(now: datetime, challenge_id: str, rng: random.Random) -> LivenessChallenge:
    steps = tuple(rng.sample(list(LivenessStep), k=STEP_COUNT))
    return LivenessChallenge(
        challenge_id=challenge_id, steps=steps, issued_at=now, expires_at=now + CHALLENGE_TTL
    )


class LivenessChecker(Protocol):
    provider: Literal["simulated"]

    def check(
        self, challenge: LivenessChallenge, completed_steps: Sequence[LivenessStep]
    ) -> LivenessStatus: ...


class SimulatedLivenessChecker:
    provider: Literal["simulated"] = "simulated"

    def check(
        self, challenge: LivenessChallenge, completed_steps: Sequence[LivenessStep]
    ) -> LivenessStatus:
        matches = tuple(completed_steps) == challenge.steps
        return LivenessStatus.PASSED if matches else LivenessStatus.FAILED
