#!/bin/bash

# LLM Agent Template - API Manual Testing Script
# Tests all implemented features using curl
#
# Usage:
#   ./test-api.sh                    # Run with default 2-second delay between tests
#   TEST_DELAY=5 ./test-api.sh       # Run with 5-second delay to avoid rate limits
#   API_BASE_URL=http://prod:8001 ./test-api.sh  # Test against different endpoint

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
API_BASE_URL="${API_BASE_URL:-http://localhost:8001}"
SESSION_ID="test-session-$(date +%s)"
DOCUMENT_ID=""
TEST_DELAY="${TEST_DELAY:-5}"  # Delay in seconds between tests to avoid rate limits

# Print functions
print_header() {
    echo -e "\n${BLUE}========================================${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}========================================${NC}\n"
}

print_test() {
    echo -e "${YELLOW}▶ $1${NC}"
}

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

print_info() {
    echo -e "${BLUE}ℹ $1${NC}"
}

# Test execution function
run_test() {
    local test_name="$1"
    local expected_status="$2"
    shift 2

    print_test "$test_name"

    # Run curl command and capture response
    response=$(curl -s -w "\n%{http_code}" "$@")

    # Extract status code (last line)
    status_code=$(echo "$response" | tail -n1)

    # Extract body (all but last line)
    body=$(echo "$response" | sed '$d')

    # Check status code
    if [ "$status_code" = "$expected_status" ]; then
        print_success "Status: $status_code (expected: $expected_status)"
        echo "$body" | jq '.' 2>/dev/null || echo "$body"
        sleep "$TEST_DELAY"  # Add delay after each test
        return 0
    else
        print_error "Status: $status_code (expected: $expected_status)"
        echo "$body" | jq '.' 2>/dev/null || echo "$body"
        sleep "$TEST_DELAY"  # Add delay even on failure
        return 1
    fi
}

# Check if jq is installed
if ! command -v jq &> /dev/null; then
    print_error "jq is not installed. Install it for better JSON formatting."
    exit 1
fi

# ============================================
# TEST 1: Health Check
# ============================================
print_header "TEST 1: Health Check (/status)"

run_test "GET /status" "200" \
    -X GET \
    "${API_BASE_URL}/status"

# ============================================
# TEST 2: Basic Chat (No RAG, No Tools)
# ============================================
print_header "TEST 2: Basic Chat (No RAG, No Tools)"

run_test "POST /chat - Simple message" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"Hello! What is 2+2?\",
        \"session_id\": \"${SESSION_ID}\",
        \"enable_rag\": false,
        \"enable_tools\": false
    }"

# ============================================
# TEST 3: Chat with Session Memory
# ============================================
print_header "TEST 3: Chat with Session Memory"

print_info "Sending first message to establish context..."
run_test "POST /chat - Message 1 (set context)" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"My name is Alice and I love Python programming.\",
        \"session_id\": \"${SESSION_ID}\",
        \"enable_rag\": false
    }"

print_info "Sending second message to test memory recall..."
run_test "POST /chat - Message 2 (test recall)" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"What is my name and what do I love?\",
        \"session_id\": \"${SESSION_ID}\",
        \"enable_rag\": false
    }"

# ============================================
# TEST 4: Chat with Optional Parameters
# ============================================
print_header "TEST 4: Chat with Optional Parameters"

run_test "POST /chat - With temperature and max_tokens" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"Tell me a very short joke.\",
        \"session_id\": \"${SESSION_ID}-params\",
        \"temperature\": 0.9,
        \"max_tokens\": 50
    }"

# ============================================
# TEST 5: Chat Input Validation
# ============================================
print_header "TEST 5: Chat Input Validation"

print_test "POST /chat - Empty message (should fail)"
run_test "Empty message validation" "422" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"\"
    }" || true

print_test "POST /chat - Invalid temperature (should fail)"
run_test "Temperature validation" "422" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"Hello\",
        \"temperature\": 3.0
    }" || true

print_test "POST /chat - Streaming not supported (should fail)"
run_test "Streaming validation" "422" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"Hello\",
        \"stream\": true
    }" || true

# ============================================
# TEST 6: RAG - Ingest Plain Text
# ============================================
print_header "TEST 6: RAG - Ingest Plain Text"

print_info "Ingesting sample text about Python..."
response=$(curl -s -w "\n%{http_code}" \
    -X POST \
    "${API_BASE_URL}/rag/ingest/text" \
    -H "Content-Type: application/json" \
    -d '{
        "text": "Python is a high-level, interpreted programming language. It was created by Guido van Rossum and first released in 1991. Python emphasizes code readability with its notable use of significant indentation. It supports multiple programming paradigms, including structured, object-oriented, and functional programming.",
        "title": "Introduction to Python Programming",
        "metadata": {
            "source": "manual_test",
            "topic": "programming"
        }
    }')

status_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

if [ "$status_code" = "200" ]; then
    print_success "Text ingestion successful"
    echo "$body" | jq '.'

    # Extract document_id for later tests
    DOCUMENT_ID=$(echo "$body" | jq -r '.document_id')
    print_info "Document ID: $DOCUMENT_ID"
else
    print_error "Text ingestion failed with status $status_code"
    echo "$body"
fi

# ============================================
# TEST 7: RAG - Ingest Another Text
# ============================================
print_header "TEST 7: RAG - Ingest Additional Text"

print_info "Ingesting text about JavaScript..."
run_test "POST /rag/ingest/text - JavaScript info" "200" \
    -X POST \
    "${API_BASE_URL}/rag/ingest/text" \
    -H "Content-Type: application/json" \
    -d '{
        "text": "JavaScript is a versatile, high-level programming language primarily used for web development. It was created by Brendan Eich in 1995. JavaScript runs in web browsers and enables interactive web pages. It is an essential part of web applications alongside HTML and CSS.",
        "title": "Introduction to JavaScript",
        "metadata": {
            "source": "manual_test",
            "topic": "programming"
        }
    }'

# ============================================
# TEST 8: RAG - Ingest URL
# ============================================
print_header "TEST 8: RAG - Ingest URL"

print_info "Ingesting content from a public URL..."
print_test "POST /rag/ingest/url - Example.com"

# Using example.com as a simple test
run_test "URL ingestion" "200" \
    -X POST \
    "${API_BASE_URL}/rag/ingest/url" \
    -H "Content-Type: application/json" \
    -d '{
        "url": "https://example.com",
        "timeout": 30
    }' || print_error "URL ingestion failed (might be expected if network/embedding issues)"

# ============================================
# TEST 9: RAG - Search
# ============================================
print_header "TEST 9: RAG - Search Ingested Documents"

print_info "Searching for 'Python programming language'..."
run_test "POST /rag/search - Python query" "200" \
    -X POST \
    "${API_BASE_URL}/rag/search" \
    -H "Content-Type: application/json" \
    -d '{
        "query": "Who created Python and when?",
        "top_k": 3,
        "use_mmr": true
    }'


print_info "Searching for 'JavaScript'..."
run_test "POST /rag/search - JavaScript query" "200" \
    -X POST \
    "${API_BASE_URL}/rag/search" \
    -H "Content-Type: application/json" \
    -d '{
        "query": "What is JavaScript used for?",
        "top_k": 3,
        "use_mmr": true
    }'

# ============================================
# TEST 10: RAG - Search with Document Filter
# ============================================
print_header "TEST 10: RAG - Search with Document Filter"

if [ -n "$DOCUMENT_ID" ]; then
    print_info "Searching only in document: $DOCUMENT_ID"
    run_test "POST /rag/search - Filtered by document_id" "200" \
        -X POST \
        "${API_BASE_URL}/rag/search" \
        -H "Content-Type: application/json" \
        -d "{
            \"query\": \"programming language\",
            \"top_k\": 5,
            \"use_mmr\": false,
            \"document_ids\": [\"${DOCUMENT_ID}\"]
        }"
else
    print_error "No document ID available for filtered search test"
fi

# ============================================
# TEST 11: Chat with RAG Enabled
# ============================================
print_header "TEST 11: Chat with RAG Enabled"

print_info "Asking question that should use ingested Python knowledge..."
run_test "POST /chat - With RAG (Python question)" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"Who created Python and when was it first released?\",
        \"session_id\": \"${SESSION_ID}-rag\",
        \"enable_rag\": true,
        \"enable_tools\": false
    }"


print_info "Asking question that should use ingested JavaScript knowledge..."
run_test "POST /chat - With RAG (JavaScript question)" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"Tell me about JavaScript and who created it.\",
        \"session_id\": \"${SESSION_ID}-rag\",
        \"enable_rag\": true,
        \"enable_tools\": false
    }"

# ============================================
# TEST 12: RAG - Ingest File
# ============================================
print_header "TEST 12: RAG - Ingest File"

print_info "Creating a temporary text file for upload..."

# Create a temporary test file
TEST_FILE="/tmp/test_document_$(date +%s).txt"
cat > "$TEST_FILE" << 'EOF'
Retrieval-Augmented Generation (RAG)

RAG is a technique that combines the power of large language models with external knowledge retrieval.
It works by first retrieving relevant documents from a knowledge base, then using those documents as context
for the language model to generate more accurate and informed responses.

Key Components:
1. Document Ingestion: Converting documents into searchable chunks
2. Embedding Generation: Creating vector representations of text
3. Vector Store: Storing embeddings for efficient similarity search
4. Retrieval: Finding relevant documents based on query similarity
5. Generation: Using retrieved context to generate responses

Benefits of RAG:
- Reduces hallucinations by grounding responses in factual data
- Allows models to access up-to-date information
- Enables domain-specific knowledge without fine-tuning
- Provides citations and sources for generated content
EOF

print_info "File created: $TEST_FILE"
cat "$TEST_FILE"

echo ""
print_test "POST /rag/ingest/file - Upload text file"

response=$(curl -s -w "\n%{http_code}" \
    -X POST \
    "${API_BASE_URL}/rag/ingest/file" \
    -F "file=@${TEST_FILE}")

status_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

if [ "$status_code" = "200" ]; then
    print_success "File ingestion successful"
    echo "$body" | jq '.'
else
    print_error "File ingestion failed with status $status_code"
    echo "$body"
fi

# Clean up test file
rm -f "$TEST_FILE"


# Test RAG search for the uploaded file content
print_info "Searching for RAG-related content from uploaded file..."
run_test "POST /rag/search - RAG query" "200" \
    -X POST \
    "${API_BASE_URL}/rag/search" \
    -H "Content-Type: application/json" \
    -d '{
        "query": "What are the key components of RAG?",
        "top_k": 3,
        "use_mmr": true
    }'

# ============================================
# TEST 13: Chat About RAG Using Ingested Document
# ============================================
print_header "TEST 13: Chat About RAG Using Ingested Content"

run_test "POST /chat - Ask about RAG components" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"What are the benefits of using RAG in LLM applications?\",
        \"session_id\": \"${SESSION_ID}-rag-doc\",
        \"enable_rag\": true
    }"

# ============================================
# TEST 14: RAG Input Validation
# ============================================
print_header "TEST 14: RAG Input Validation"

print_test "POST /rag/ingest/text - Empty text (should fail)"
run_test "Empty text validation" "422" \
    -X POST \
    "${API_BASE_URL}/rag/ingest/text" \
    -H "Content-Type: application/json" \
    -d '{
        "text": ""
    }' || true

print_test "POST /rag/ingest/url - Invalid URL (should fail)"
run_test "Invalid URL validation" "422" \
    -X POST \
    "${API_BASE_URL}/rag/ingest/url" \
    -H "Content-Type: application/json" \
    -d '{
        "url": "not-a-valid-url"
    }' || true

print_test "POST /rag/search - Empty query (should fail)"
run_test "Empty query validation" "422" \
    -X POST \
    "${API_BASE_URL}/rag/search" \
    -H "Content-Type: application/json" \
    -d '{
        "query": ""
    }' || true

# ============================================
# TEST 15: Chat with Web Search Tool
# ============================================
print_header "TEST 15: Chat with Web Search Tool"

print_info "Asking a question that requires current information..."
run_test "POST /chat - With tools (current events)" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"What are the latest developments in AI in 2025?\",
        \"session_id\": \"${SESSION_ID}-tools\",
        \"enable_tools\": true,
        \"enable_rag\": false
    }"


print_info "Asking a specific question that should trigger web search..."
run_test "POST /chat - With tools (specific query)" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"What is the latest version of Python?\",
        \"session_id\": \"${SESSION_ID}-tools\",
        \"enable_tools\": true,
        \"enable_rag\": false
    }"


# ============================================
# TEST 16: Chat with Tools Disabled
# ============================================
print_header "TEST 16: Chat with Tools Disabled"

print_info "Same question as before but with tools disabled..."
run_test "POST /chat - Without tools (current events)" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"What happened in the news today?\",
        \"session_id\": \"${SESSION_ID}-no-tools\",
        \"enable_tools\": false,
        \"enable_rag\": false
    }"


# ============================================
# TEST 17: Chat with Tools and RAG Combined
# ============================================
print_header "TEST 17: Chat with Tools and RAG Combined"

print_info "First, ingest some internal policy knowledge..."
run_test "POST /rag/ingest/text - Company policy" "200" \
    -X POST \
    "${API_BASE_URL}/rag/ingest/text" \
    -H "Content-Type: application/json" \
    -d '{
        "text": "Company AI Policy: All AI tools and language models must be approved by the security team before deployment. We prioritize data privacy and require all AI systems to comply with GDPR and SOC 2 standards. External API calls must be logged and monitored.",
        "title": "Internal AI Governance Policy",
        "metadata": {
            "source": "manual_test",
            "topic": "policy",
            "department": "security"
        }
    }'


print_info "Now ask a question combining internal policy with current web info..."
run_test "POST /chat - With tools and RAG (hybrid)" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"What are the latest AI tools available, and what policies do we have about using them?\",
        \"session_id\": \"${SESSION_ID}-hybrid\",
        \"enable_tools\": true,
        \"enable_rag\": true
    }"


# ============================================
# TEST 18: Multi-turn Conversation with Tools
# ============================================
print_header "TEST 18: Multi-turn Conversation with Tools"

print_info "First question - establish context with web search..."
run_test "POST /chat - First question with tools" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"What is TypeScript?\",
        \"session_id\": \"${SESSION_ID}-multiturn\",
        \"enable_tools\": true
    }"


print_info "Follow-up question - should use session memory..."
run_test "POST /chat - Follow-up with context" "200" \
    -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"What are its main advantages over JavaScript?\",
        \"session_id\": \"${SESSION_ID}-multiturn\",
        \"enable_tools\": true
    }"

# ============================================
# SUMMARY
# ============================================
print_header "TEST SUMMARY"

echo -e "${GREEN}✓ All tests completed!${NC}"
echo ""
echo "Tested features:"
echo "  ✓ Status endpoint"
echo "  ✓ Basic chat functionality"
echo "  ✓ Session-based memory"
echo "  ✓ Optional parameters (temperature, max_tokens)"
echo "  ✓ Input validation for chat"
echo "  ✓ RAG text ingestion"
echo "  ✓ RAG URL ingestion"
echo "  ✓ RAG file ingestion"
echo "  ✓ RAG search (with and without filters)"
echo "  ✓ Chat with RAG enabled"
echo "  ✓ Input validation for RAG endpoints"
echo "  ✓ Web search tool (enable_tools=true)"
echo "  ✓ Chat without tools (enable_tools=false)"
echo "  ✓ Hybrid: Tools + RAG combined"
echo "  ✓ Multi-turn conversations with tools"
echo ""
print_info "Session ID used: $SESSION_ID"
if [ -n "$DOCUMENT_ID" ]; then
    print_info "Sample Document ID: $DOCUMENT_ID"
fi
echo ""
print_success "Manual API testing complete!"
