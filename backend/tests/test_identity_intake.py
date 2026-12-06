from __future__ import annotations

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from loan_wizard.schemas.identity import (
    SCENARIO_LETTERS,
    IdentitySubmission,
    Scenario,
    claim_from_submission,
    summary_from_claim,
)
from tests.flows import SYNTHETIC_AADHAAR, identity_payload


def submission(**overrides: str) -> IdentitySubmission:
    return IdentitySubmission(**identity_payload(**overrides))


class TestPan:
    def test_synthetic_pan_is_accepted_and_normalised(self):
        assert submission(pan="tst pc1234x").pan == "TSTPC1234X"

    @pytest.mark.parametrize("pan", ["ABCDE1234F", "AAAPA1234B", "TSTPC1234"])
    def test_real_looking_or_malformed_pans_are_rejected(self, pan):
        with pytest.raises(ValidationError):
            submission(pan=pan)

    def test_error_message_never_echoes_the_value(self):
        with pytest.raises(ValidationError) as caught:
            submission(pan="ABCDE1234F")
        assert "ABCDE1234F" not in str(caught.value)
        assert "synthetic" in str(caught.value)

    def test_unknown_scenario_letter_is_rejected(self):
        with pytest.raises(ValidationError, match="scenario letter"):
            submission(pan="TSTPZ1234X")

    @pytest.mark.parametrize(("letter", "scenario"), list(SCENARIO_LETTERS.items()))
    def test_every_letter_selects_its_scenario(self, letter, scenario):
        claim = claim_from_submission(submission(pan=f"TSTP{letter}1234X"))
        assert claim.scenario is scenario


class TestAadhaar:
    @pytest.mark.parametrize("number", ["234567890123", "999988887777", "512345678901"])
    def test_numbers_that_could_be_real_are_rejected(self, number):
        with pytest.raises(ValidationError, match="synthetic"):
            submission(aadhaar=number)

    @pytest.mark.parametrize("number", ["12345", "abcdefghijkl", "1122334455667"])
    def test_wrong_shape_is_rejected(self, number):
        with pytest.raises(ValidationError):
            submission(aadhaar=number)

    def test_spaces_and_hyphens_are_accepted(self):
        assert submission(aadhaar="1122 3344 5566").aadhaar == SYNTHETIC_AADHAAR
        assert submission(aadhaar="1122-3344-5566").aadhaar == SYNTHETIC_AADHAAR


class TestOtherFields:
    def test_future_date_of_birth_is_rejected(self):
        with pytest.raises(ValidationError):
            submission(date_of_birth=(date.today() + timedelta(days=1)).isoformat())

    def test_ancient_date_of_birth_is_rejected(self):
        with pytest.raises(ValidationError):
            submission(date_of_birth="1850-01-01")

    @pytest.mark.parametrize("region", ["K", "KAR", "K1", ""])
    def test_region_must_be_a_two_letter_code(self, region):
        with pytest.raises(ValidationError):
            submission(region=region)

    def test_region_is_uppercased(self):
        assert submission(region="ka").region == "KA"

    def test_extra_fields_are_rejected(self):
        with pytest.raises(ValidationError):
            IdentitySubmission(**identity_payload(), kyc_status="verified")


class TestWhatIsKept:
    def test_only_masked_values_survive(self):
        claim = claim_from_submission(submission())
        dumped = claim.model_dump_json()
        assert "TSTPC1234X" not in dumped
        assert SYNTHETIC_AADHAAR not in dumped
        assert claim.pan_masked == "TST******X"
        assert claim.aadhaar_last4 == "5566"
        assert summary_from_claim(claim).aadhaar_masked == "XXXX XXXX 5566"

    def test_seed_is_deterministic_and_not_the_pan_digits(self):
        a = claim_from_submission(submission())
        b = claim_from_submission(submission())
        assert a.seed == b.seed
        assert a.seed != 1234
        assert a.seed != claim_from_submission(submission(pan="TSTPC9999X")).seed

    def test_repr_hides_the_numbers(self):
        text = repr(submission())
        assert "TSTPC1234X" not in text
        assert SYNTHETIC_AADHAAR not in text
        assert claim_from_submission(submission()).scenario is Scenario.CLEAN
