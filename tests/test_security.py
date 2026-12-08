from app.security import input_guard,output_guard,redact

def test_secret_blocked(): assert input_guard("API_KEY=secret123")[0] is False

def test_email_blocked(): assert output_guard("contact me at test@example.com")[0] is False

def test_redaction(): assert "test@example.com" not in redact("test@example.com")
