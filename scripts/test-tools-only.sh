#!/bin/bash

# Quick test script for tool functionality only

API_BASE_URL="http://localhost:8001"
SESSION_ID="test-session-$(date +%s)"

# Colors
GREEN='\033[0;32m'
RED='\033[0;31m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}========================================"
echo "Testing Web Search Tool"
echo -e "========================================${NC}\n"

echo -e "${BLUE}Test 1: Question requiring current information${NC}"
curl -s -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"What are the latest developments in AI in 2025?\",
        \"session_id\": \"${SESSION_ID}-tools\",
        \"enable_tools\": true,
        \"enable_rag\": false
    }" | jq '.'

echo -e "\n${BLUE}Test 2: Specific query (Python version)${NC}"
curl -s -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"What is the latest version of Python?\",
        \"session_id\": \"${SESSION_ID}-tools\",
        \"enable_tools\": true,
        \"enable_rag\": false
    }" | jq '.'

echo -e "\n${BLUE}Test 3: Same question without tools (control)${NC}"
curl -s -X POST \
    "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{
        \"message\": \"What happened in the news today?\",
        \"session_id\": \"${SESSION_ID}-no-tools\",
        \"enable_tools\": false,
        \"enable_rag\": false
    }" | jq '.'

echo -e "\n${GREEN}Tool tests complete!${NC}"
