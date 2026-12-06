import pytest
from app.layers.l2_pii_validation import L2PIIValidator, PIIValidationReport

@pytest.fixture
def validator():
    return L2PIIValidator()

class TestCPFValidation:
    def test_valid_cpf(self, validator):
        report = validator.validate({"cpf": "123.456.789-09"}) # CPF fictício válido
        # Nota: 123.456.789-09 é um CPF válido matematicamente.
        assert report.fields["cpf"].valid is True
        assert report.fields["cpf"].normalized == "12345678909"

    def test_invalid_cpf_check_digit(self, validator):
        report = validator.validate({"cpf": "123.456.789-00"})
        assert report.fields["cpf"].valid is False
        assert "Dígito verificador" in report.fields["cpf"].error

    def test_invalid_cpf_repeated_digits(self, validator):
        report = validator.validate({"cpf": "111.111.111-11"})
        assert report.fields["cpf"].valid is False
        assert "repetidos" in report.fields["cpf"].error

class TestPhoneValidation:
    def test_valid_mobile(self, validator):
        report = validator.validate({"telefone": "(11) 99999-9999"})
        assert report.fields["telefone"].valid is True
        assert report.fields["telefone"].normalized == "11999999999"

    def test_valid_landline(self, validator):
        report = validator.validate({"telefone": "1133334444"})
        assert report.fields["telefone"].valid is True

    def test_invalid_mobile_missing_9(self, validator):
        report = validator.validate({"telefone": "11888888888"})
        assert report.fields["telefone"].valid is False
        assert "iniciar com 9" in report.fields["telefone"].error

class TestAgeValidation:
    def test_valid_age_int(self, validator):
        report = validator.validate({"idade": 35})
        assert report.fields["idade"].valid is True
        assert report.fields["idade"].normalized == "35"

    def test_valid_age_str(self, validator):
        report = validator.validate({"idade": "35"})
        assert report.fields["idade"].valid is True

    def test_invalid_age_out_of_bounds(self, validator):
        report = validator.validate({"idade": 150})
        assert report.fields["idade"].valid is False
        assert "fora do range" in report.fields["idade"].error

    def test_invalid_age_text(self, validator):
        # A L2 é determinística. Texto "trinta e cinco" falha e vai para L8.
        report = validator.validate({"idade": "trinta e cinco"})
        assert report.fields["idade"].valid is False
        assert "numérico" in report.fields["idade"].error

class TestEmailValidation:
    def test_valid_email(self, validator):
        report = validator.validate({"email": "User.Name+tag@Domain.Co.uk"})
        assert report.fields["email"].valid is True
        assert report.fields["email"].normalized == "user.name+tag@domain.co.uk"

    def test_invalid_email(self, validator):
        report = validator.validate({"email": "user@domain"})
        assert report.fields["email"].valid is False

class TestReportIntegration:
    def test_all_valid_property(self, validator):
        slots = {"cpf": "123.456.789-09", "idade": "30"}
        report = validator.validate(slots)
        assert report.all_valid is True

    def test_partial_failure_non_blocking(self, validator):
        slots = {"cpf": "000.000.000-00", "email": "valid@email.com"}
        report = validator.validate(slots)
        assert report.all_valid is False
        assert report.fields["cpf"].valid is False
        assert report.fields["email"].valid is True # Email não foi bloqueado