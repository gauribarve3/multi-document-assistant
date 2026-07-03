from app.services.pii import pii_redactor

def test_email_redaction():
    text = "Contact me at test@example.com or user.name+tag@domain.co.uk."
    redacted, logs = pii_redactor.redact(text)
    assert "[EMAIL_REDACTED]" in redacted
    assert "test@example.com" in [l["original"] for l in logs]
    assert "user.name+tag@domain.co.uk" in [l["original"] for l in logs]

def test_phone_redaction():
    text = "Call me at +1 (123) 456-7890 or 987-654-3210."
    redacted, logs = pii_redactor.redact(text)
    assert "[PHONE_REDACTED]" in redacted
    assert len(logs) >= 2

def test_ssn_redaction():
    text = "My SSN is 000-12-3456."
    redacted, logs = pii_redactor.redact(text)
    assert "[IDENTIFIER_REDACTED]" in redacted
    assert any(l["type"] == "SSN_IDENTIFIER" for l in logs)
