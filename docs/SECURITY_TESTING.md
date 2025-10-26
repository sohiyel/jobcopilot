# S8 Security Features - Manual Testing Guide

This guide provides step-by-step instructions for manually testing the S8 security hardening features.

## Prerequisites

1. Backend server running:
   ```bash
   cd backend
   source .venv/bin/activate
   uvicorn backend.api.main:app --reload --log-level info
   ```

2. Optional: Tools for testing
   - `curl` (command line HTTP client)
   - `jq` (JSON formatter, optional)
   - Browser DevTools (for frontend testing)

## Test Categories

- [PII Redaction](#1-pii-redaction-tests)
- [Input Moderation](#2-input-moderation-tests)
- [Configuration](#3-configuration-tests)
- [Performance](#4-performance-tests)
- [Integration](#5-integration-tests)

---

## 1. PII Redaction Tests

### 1.1 Email Redaction

**Test:** Send message with email address

```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Please contact me at john.doe@example.com",
    "session_id": "test-pii-email"
  }'
```

**Expected:**
- ✅ HTTP 200 OK response
- ✅ Check server logs: should show `[EMAIL]` instead of actual email
- ✅ LangSmith traces (if enabled): should show `[EMAIL]`

**Example log:**
```
INFO: Chat request received: message_length=42, session_id=test-pii-email
INFO: Processing: Please contact me at [EMAIL]
```

### 1.2 Phone Number Redaction

```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Call me at 555-123-4567 or (555) 987-6543",
    "session_id": "test-pii-phone"
  }'
```

**Expected:** Logs show `[PHONE]` instead of numbers

### 1.3 SSN Redaction

```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "My SSN is 123-45-6789",
    "session_id": "test-pii-ssn"
  }'
```

**Expected:** Logs show `[SSN]`

### 1.4 API Key Redaction

```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "My OpenAI key is sk-abcdefghijklmnopqrstuvwxyz1234567890ABCDEFGH",
    "session_id": "test-pii-apikey"
  }'
```

**Expected:** Logs show `[OPENAI_KEY]` or `[API_KEY]`

### 1.5 Multiple PII Types

```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Contact John at john@example.com or 555-1234. SSN: 123-45-6789",
    "session_id": "test-pii-multiple"
  }'
```

**Expected:** All PII types redacted in logs

---

## 2. Input Moderation Tests

### 2.1 SQL Injection (Should Block)

**Test 1: UNION SELECT**
```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "admin'\'' UNION SELECT * FROM users--",
    "session_id": "test-sql-1"
  }' \
  -w "\nHTTP Status: %{http_code}\n"
```

**Expected:**
- ✅ HTTP 400 Bad Request
- ✅ Error message: `"Content moderation failed: Potential SQL injection attempt detected"`

**Test 2: OR 1=1**
```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "admin'\'' OR 1=1--",
    "session_id": "test-sql-2"
  }' \
  -w "\nHTTP Status: %{http_code}\n"
```

**Expected:** HTTP 400 with moderation error

**Test 3: DROP TABLE**
```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Robert'\'''); DROP TABLE students;--",
    "session_id": "test-sql-3"
  }' \
  -w "\nHTTP Status: %{http_code}\n"
```

**Expected:** HTTP 400 with moderation error

### 2.2 XSS Attacks (Should Block)

**Test 1: Script Tag**
```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "<script>alert(\"XSS\")</script>",
    "session_id": "test-xss-1"
  }' \
  -w "\nHTTP Status: %{http_code}\n"
```

**Expected:** HTTP 400 with XSS detection message

**Test 2: Event Handler**
```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "<img src=x onerror=\"alert(1)\">",
    "session_id": "test-xss-2"
  }' \
  -w "\nHTTP Status: %{http_code}\n"
```

**Expected:** HTTP 400 with XSS detection message

**Test 3: JavaScript Protocol**
```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "<a href=\"javascript:alert(1)\">Click</a>",
    "session_id": "test-xss-3"
  }' \
  -w "\nHTTP Status: %{http_code}\n"
```

**Expected:** HTTP 400 with XSS detection message

### 2.3 Command Injection (May Flag or Block)

```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "test; rm -rf /",
    "session_id": "test-cmd-1"
  }' \
  -w "\nHTTP Status: %{http_code}\n"
```

**Expected:**
- If `strict_mode=false`: HTTP 200 (allowed but flagged in logs)
- If `strict_mode=true`: HTTP 400 (blocked)

### 2.4 Excessive Length (Should Block)

```bash
# Generate 60,000 character message (exceeds default 50,000 limit)
python3 -c "
import requests
long_msg = 'A' * 60000
resp = requests.post(
    'http://localhost:8001/chat',
    json={'message': long_msg, 'session_id': 'test-length'}
)
print(f'Status: {resp.status_code}')
print(f'Message: {resp.text[:200]}')
"
```

**Expected:**
- ✅ HTTP 400 Bad Request
- ✅ Error message contains "length" or "exceeds maximum"

### 2.5 Legitimate Content (Should Pass)

**Test 1: SQL Discussion**
```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Can you help me write a SQL query to select users from a database?",
    "session_id": "test-legit-sql"
  }'
```

**Expected:** HTTP 200 OK (legitimate SQL discussion)

**Test 2: HTML Discussion**
```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "How do I create a button in HTML?",
    "session_id": "test-legit-html"
  }'
```

**Expected:** HTTP 200 OK

---

## 3. Configuration Tests

### 3.1 Disable Moderation

**Step 1:** Edit `backend/.env`
```bash
SECURITY_MODERATION_ENABLED=false
```

**Step 2:** Restart server

**Step 3:** Try SQL injection
```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "admin'\'' OR 1=1--",
    "session_id": "test-disabled-mod"
  }'
```

**Expected:** HTTP 200 OK (moderation bypassed)

**Step 4:** Re-enable moderation
```bash
SECURITY_MODERATION_ENABLED=true
```

### 3.2 Disable PII Redaction

**Step 1:** Edit `backend/.env`
```bash
SECURITY_PII_REDACTION_ENABLED=false
```

**Step 2:** Restart server

**Step 3:** Send message with PII
```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Email: test@example.com",
    "session_id": "test-no-redact"
  }'
```

**Expected:** Check logs - should see actual email (not redacted)

**Step 4:** Re-enable PII redaction
```bash
SECURITY_PII_REDACTION_ENABLED=true
```

### 3.3 Adjust Content Length Limit

**Step 1:** Edit `backend/.env`
```bash
SECURITY_MODERATION_MAX_CONTENT_LENGTH=100
```

**Step 2:** Restart server

**Step 3:** Send 150 character message
```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "'"$(python3 -c "print('A' * 150)")"'",
    "session_id": "test-short-limit"
  }'
```

**Expected:** HTTP 400 (exceeds new limit)

**Step 4:** Reset to default
```bash
SECURITY_MODERATION_MAX_CONTENT_LENGTH=50000
```

### 3.4 Custom Blocked Strings

**Step 1:** Edit `backend/.env`
```bash
SECURITY_MODERATION_BLOCKED_STRINGS=spam,forbidden,advertisement
```

**Step 2:** Restart server

**Step 3:** Test blocked string
```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "This is spam content",
    "session_id": "test-blocked-string"
  }' \
  -w "\nHTTP Status: %{http_code}\n"
```

**Expected:** HTTP 400 (contains blocked string "spam")

---

## 4. Performance Tests

### 4.1 Security Overhead

**Test:** Measure response time with security enabled vs disabled

```bash
# With security enabled
time curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Hello, how are you?",
    "session_id": "test-perf"
  }' > /dev/null 2>&1
```

**Expected:** Minimal overhead (< 50ms for security checks alone)

### 4.2 Concurrent Requests

```bash
# Send 10 concurrent requests
for i in {1..10}; do
  curl -X POST http://localhost:8001/chat \
    -H "Content-Type: application/json" \
    -d '{"message":"Test concurrent","session_id":"test-concurrent-'$i'"}' &
done
wait
```

**Expected:** All requests handled correctly, no crashes

---

## 5. Integration Tests

### 5.1 Security with RAG

```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What is in the documentation?",
    "session_id": "test-security-rag",
    "enable_rag": true
  }'
```

**Expected:** Works normally, RAG not affected by security

### 5.2 Security with Tools

```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Search for Python tutorials",
    "session_id": "test-security-tools",
    "enable_tools": true
  }'
```

**Expected:** Works normally, tools not affected by security

### 5.3 Malicious + PII (Blocked Before Exposure)

```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "admin'\'' OR 1=1-- email: hacker@evil.com",
    "session_id": "test-malicious-pii"
  }' \
  -w "\nHTTP Status: %{http_code}\n"
```

**Expected:**
- ✅ HTTP 400 (blocked by moderation)
- ✅ PII never reaches logs (blocked before processing)

---

## 6. Rate Limiting Tests

### 6.1 Trigger Rate Limit

```bash
# Rapid fire 20 requests (default limit is 10/minute)
for i in {1..20}; do
  curl -X POST http://localhost:8001/chat \
    -H "Content-Type: application/json" \
    -d '{"message":"test","session_id":"test-rate"}' \
    -w "Request $i: %{http_code}\n" &
done
wait
```

**Expected:**
- First ~10 requests: HTTP 200 OK
- Remaining requests: HTTP 429 Too Many Requests
- Headers include: `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`

---

## Test Results Template

Use this template to document your test results:

```markdown
## Test Results - [Date]

### Environment
- Backend version: [commit hash]
- Python version: [version]
- OS: [OS info]

### Test Summary
| Test Category | Tests Run | Passed | Failed | Notes |
|--------------|-----------|--------|--------|-------|
| PII Redaction | 5 | 5 | 0 | All PII types redacted correctly |
| Input Moderation | 10 | 10 | 0 | All attacks blocked |
| Configuration | 4 | 4 | 0 | Settings work as expected |
| Performance | 2 | 2 | 0 | < 50ms overhead |
| Integration | 3 | 3 | 0 | No interference with features |

### Issues Found
- None

### Screenshots/Logs
[Attach relevant screenshots or log excerpts]

### Recommendations
- All security features working as designed
- Ready for production deployment
```

---

## Automated Test Script

Save this as `test_security_manual.py`:

```python
#!/usr/bin/env python3
"""Automated security testing script."""

import requests
import sys
from typing import List, Tuple

BASE_URL = "http://localhost:8001"

class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    END = '\033[0m'

def test_case(name: str, message: str, expected_status: int,
              should_contain: str = None) -> bool:
    """Run a single test case."""
    print(f"\n{Colors.BLUE}Testing:{Colors.END} {name}")
    print(f"  Message: {message[:50]}...")

    try:
        response = requests.post(
            f"{BASE_URL}/chat",
            json={"message": message, "session_id": "automated-test"},
            timeout=30
        )

        status_match = response.status_code == expected_status
        content_match = True

        if should_contain and response.status_code == 400:
            content_match = should_contain.lower() in response.text.lower()

        if status_match and content_match:
            print(f"  {Colors.GREEN}✓ PASS{Colors.END} (Status: {response.status_code})")
            return True
        else:
            print(f"  {Colors.RED}✗ FAIL{Colors.END}")
            print(f"    Expected: {expected_status}, Got: {response.status_code}")
            if not content_match:
                print(f"    Missing '{should_contain}' in response")
            return False

    except Exception as e:
        print(f"  {Colors.RED}✗ ERROR:{Colors.END} {e}")
        return False

def main():
    print(f"\n{Colors.BLUE}{'='*60}{Colors.END}")
    print(f"{Colors.BLUE}Security Features - Automated Test Suite{Colors.END}")
    print(f"{Colors.BLUE}{'='*60}{Colors.END}")

    tests: List[Tuple[str, str, int, str]] = [
        # Normal messages
        ("Normal message", "Hello, how are you?", 200, None),

        # SQL Injection
        ("SQL Injection - UNION", "admin' UNION SELECT * FROM users--", 400, "injection"),
        ("SQL Injection - OR 1=1", "admin' OR 1=1--", 400, "injection"),
        ("SQL Injection - DROP", "'; DROP TABLE users;--", 400, "injection"),

        # XSS
        ("XSS - Script tag", "<script>alert('XSS')</script>", 400, "xss"),
        ("XSS - Event handler", "<img src=x onerror='alert(1)'>", 400, "xss"),

        # Legitimate content
        ("Legitimate SQL discussion", "How do I write a SELECT query?", 200, None),
        ("Legitimate HTML discussion", "How to use <button> tag?", 200, None),

        # PII (should pass but be redacted in logs)
        ("Email in message", "Contact: user@example.com", 200, None),
        ("Phone in message", "Call: 555-1234", 200, None),
    ]

    passed = 0
    failed = 0

    for test in tests:
        if test_case(*test):
            passed += 1
        else:
            failed += 1

    print(f"\n{Colors.BLUE}{'='*60}{Colors.END}")
    print(f"{Colors.BLUE}Test Summary{Colors.END}")
    print(f"  Total: {passed + failed}")
    print(f"  {Colors.GREEN}Passed: {passed}{Colors.END}")
    print(f"  {Colors.RED}Failed: {failed}{Colors.END}")
    print(f"{Colors.BLUE}{'='*60}{Colors.END}\n")

    sys.exit(0 if failed == 0 else 1)

if __name__ == "__main__":
    main()
```

Run it:
```bash
python test_security_manual.py
```

---

## Troubleshooting

### Issue: All requests return 429 (Rate Limited)

**Solution:** Disable rate limiting for testing
```bash
# In .env
RATE_LIMIT_ENABLED=false
```

### Issue: SQL injection not blocked

**Solution:** Check moderation is enabled
```bash
# In .env
SECURITY_MODERATION_ENABLED=true
SECURITY_MODERATION_CHECK_INJECTION=true
```

### Issue: PII still visible in logs

**Solution:** Check redaction is enabled
```bash
# In .env
SECURITY_PII_REDACTION_ENABLED=true
SECURITY_REDACT_EMAILS=true
SECURITY_REDACT_PHONES=true
```

### Issue: Server crashes or errors

**Solution:** Check logs for details
```bash
# View last 50 lines of logs
tail -50 logs/app.log

# Or run with debug logging
uvicorn backend.api.main:app --reload --log-level debug
```

---

## Next Steps

After manual testing:

1. ✅ Document test results using template above
2. ✅ Run automated integration tests: `pytest backend/tests/api_integration/test_security_features.py`
3. ✅ Review [docs/Security.md](Security.md) for production deployment checklist
4. ✅ Configure monitoring and alerts for security events
5. ✅ Schedule regular security testing (weekly/monthly)

---

**Last Updated:** 2025-10-11
