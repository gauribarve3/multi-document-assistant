import re
from typing import Tuple, List, Dict, Any

class PIIRedactor:
    def __init__(self):
        # Email pattern
        self.email_regex = re.compile(
            r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}',
            re.IGNORECASE
        )
        
        # Phone number pattern (various formats: +1-123-456-7890, (123) 456-7890, 123-456-7890, etc.)
        self.phone_regex = re.compile(
            r'(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}'
        )
        
        # Common National Identifiers (like US SSN: 000-00-0000 or generic ID patterns)
        self.ssn_regex = re.compile(
            r'\b\d{3}-\d{2}-\d{4}\b'
        )
        
        # General numeric identifier sequences (12-16 digits like credit card or local IDs)
        self.id_regex = re.compile(
            r'\b\d{4}[-.\s]?\d{4}[-.\s]?\d{4}[-.\s]?\d{4}\b|\b\d{12,16}\b'
        )

    def redact(self, text: str) -> Tuple[str, List[Dict[str, Any]]]:
        """
        Redacts PII from text and returns the redacted text along with redaction logs.
        """
        if not text:
            return "", []

        redacted_text = text
        logs = []

        # Redact Emails
        emails = self.email_regex.findall(redacted_text)
        for email in set(emails):
            logs.append({"type": "EMAIL", "original": email})
            redacted_text = redacted_text.replace(email, "[EMAIL_REDACTED]")

        # Redact Phone Numbers
        phones = self.phone_regex.findall(redacted_text)
        # Note: findall returns tuples or strings depending on groups. Let's ensure string matching.
        # Find all matches using finditer to get exact text
        phone_matches = [m.group(0) for m in self.phone_regex.finditer(redacted_text)]
        for phone in set(phone_matches):
            logs.append({"type": "PHONE", "original": phone})
            redacted_text = redacted_text.replace(phone, "[PHONE_REDACTED]")

        # Redact SSNs
        ssns = self.ssn_regex.findall(redacted_text)
        for ssn in set(ssns):
            logs.append({"type": "SSN_IDENTIFIER", "original": ssn})
            redacted_text = redacted_text.replace(ssn, "[IDENTIFIER_REDACTED]")

        # Redact Credit Cards/Large Identifiers
        ids = [m.group(0) for m in self.id_regex.finditer(redacted_text)]
        for identifier in set(ids):
            logs.append({"type": "CARD_IDENTIFIER", "original": identifier})
            redacted_text = redacted_text.replace(identifier, "[IDENTIFIER_REDACTED]")

        return redacted_text, logs

pii_redactor = PIIRedactor()
