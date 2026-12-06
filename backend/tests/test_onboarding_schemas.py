from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from loan_wizard.schemas import EmploymentType
from loan_wizard.schemas.onboarding import ApplicationFieldsUpdate, SubmitRequest


class TestFullName:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("  Asha   Rao ", "Asha Rao"),
            ("Mary-Anne O'Neil", "Mary-Anne O'Neil"),
            ("आशा राव", "आशा राव"),  # Devanagari vowel signs are marks, not letters
            ("ಅಶಾ ರಾವ್", "ಅಶಾ ರಾವ್"),
        ],
    )
    def test_accepts_real_names_and_normalises_spacing(self, raw, expected):
        assert ApplicationFieldsUpdate(full_name=raw).full_name == expected

    @pytest.mark.parametrize("raw", ["A", "  ", "Asha123", "Asha_Rao", "Asha <b>", "x" * 101])
    def test_rejects_bad_names(self, raw):
        with pytest.raises(ValidationError):
            ApplicationFieldsUpdate(full_name=raw)


class TestNumbers:
    def test_money_accepts_strings_and_two_decimals(self):
        update = ApplicationFieldsUpdate(monthly_income="50000.25")
        assert update.monthly_income == Decimal("50000.25")

    @pytest.mark.parametrize("raw", ["0", "-5", "abc", "10.123", "100000001", "NaN", "Infinity"])
    def test_money_rejects_bad_values(self, raw):
        with pytest.raises(ValidationError):
            ApplicationFieldsUpdate(requested_amount=raw)

    @pytest.mark.parametrize("months", [0, 121, -1])
    def test_tenure_bounds(self, months):
        with pytest.raises(ValidationError):
            ApplicationFieldsUpdate(requested_tenure_months=months)

    def test_tenure_must_be_whole_months(self):
        with pytest.raises(ValidationError):
            ApplicationFieldsUpdate(requested_tenure_months=12.5)


class TestUpdateShape:
    def test_empty_update_is_rejected(self):
        with pytest.raises(ValidationError, match="at least one field"):
            ApplicationFieldsUpdate()

    def test_unknown_fields_are_rejected(self):
        with pytest.raises(ValidationError):
            ApplicationFieldsUpdate(full_name="Asha Rao", approved=True)

    def test_explicit_null_counts_as_a_provided_field(self):
        update = ApplicationFieldsUpdate(full_name=None)
        assert update.model_fields_set == {"full_name"}

    def test_employment_type_must_be_a_known_option(self):
        assert ApplicationFieldsUpdate(employment_type="salaried").employment_type is (
            EmploymentType.SALARIED
        )
        with pytest.raises(ValidationError):
            ApplicationFieldsUpdate(employment_type="astronaut")


def test_submit_request_needs_the_acknowledgement_field():
    with pytest.raises(ValidationError):
        SubmitRequest()
