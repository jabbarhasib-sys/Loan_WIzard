from __future__ import annotations

from pathlib import Path

import pytest

from loan_wizard.contracts import stale_files
from loan_wizard.schemas.onboarding import ApplicationView, SubmitResponse

SHARED = Path(__file__).resolve().parents[2] / "shared" / "schemas"


@pytest.mark.skipif(not SHARED.exists(), reason="shared/ is not mounted (backend-only container)")
def test_shared_schemas_match_the_models():
    assert stale_files(SHARED) == [], "run `make schemas` and commit shared/schemas"


def test_submit_response_can_only_say_no_decision_was_made():
    schema = SubmitResponse.model_json_schema(mode="serialization")
    assert schema["properties"]["decision_made"]["const"] is False


def test_money_is_serialised_as_a_string_for_exactness():
    schema = ApplicationView.model_json_schema(mode="serialization")
    income = schema["$defs"]["ApplicationFields"]["properties"]["monthly_income"]
    assert {"type": "string"} in income["anyOf"]
