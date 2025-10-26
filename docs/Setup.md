# Setup Guide

This document provides detailed instructions for setting up the LLM Agent Template project for local development.

## Prerequisites

- Python 3.11 or higher
- Node.js 20 or higher
- Docker and Docker Compose (for local development)
- Git

## Quick Start

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd jobcopilot
   ```

2. **Set up environment variables**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and add your API keys:
   - `OPENAI_API_KEY` - Your OpenAI API key (optional for development)
   - `LANGSMITH_API_KEY` - Your LangSmith API key (optional)

3. **Install dependencies**
   ```bash
   make setup
   ```
   This will:
   - Create a Python virtual environment
   - Install backend dependencies
   - Install frontend dependencies
   - Set up pre-commit hooks

4. **Run the development stack**
   ```bash
   make dev
   ```
   This starts:
   - Backend API at http://localhost:8000
   - Frontend at http://localhost:5173
   - PostgreSQL database at localhost:5432
   - Vector database (pgvector) at localhost:6432

## Backend Setup

### Manual Setup

1. **Create virtual environment**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r backend/requirements-dev.txt
   ```

3. **Run backend server**
   ```bash
   uvicorn backend.api.main:app --reload --host 0.0.0.0 --port 8000
   ```

### Backend Testing
```bash
make test:backend  # Run tests
make lint:backend  # Run linter
```

## Frontend Setup

### Manual Setup

1. **Install dependencies**
   ```bash
   cd frontend
   npm install
   ```

2. **Run development server**
   ```bash
   npm run dev
   ```

3. **Build for production**
   ```bash
   npm run build
   ```

### Frontend Testing
```bash
cd frontend
npm run test   # Run tests
npm run lint   # Run linter
```

## Environment Configuration

### Required Variables
None required for basic development setup.

### LLM Provider Configuration
- `OPENAI_API_KEY` - Required for OpenAI provider (production)
- `LLM_PROVIDER` - Provider to use (default: "openai")
- `LLM_MODEL` - Model name (default: "gpt-4o-mini")
- `LLM_TEMPERATURE` - Sampling temperature 0-2 (default: 0.7)
- `LLM_TIMEOUT` - Request timeout in seconds (default: 30)
- `LLM_MAX_RETRIES` - Retry attempts (default: 3)
- `LLM_MAX_TOKENS` - Max tokens in response (optional)

### Observability
- `LANGSMITH_API_KEY` - Required for LangSmith tracing (optional)

### API Configuration
- `RATE_LIMIT_ENABLED` - Enable/disable rate limiting (default: true)
- `RATE_LIMIT_REQUESTS` - Number of requests allowed (default: 10)
- `RATE_LIMIT_PERIOD` - Time period in seconds (default: 60)
- `CORS_ORIGINS` - Comma-separated list of allowed origins (default: "http://localhost:5173,http://127.0.0.1:5173")
- `CORS_ALLOW_METHODS` - Comma-separated list of allowed HTTP methods (default: "GET,POST,PUT,DELETE,OPTIONS")
- `CORS_ALLOW_HEADERS` - Comma-separated list of allowed headers (default: "Content-Type,Authorization")

### Database Configuration
The following variables are used by Docker Compose:
- `POSTGRES_USER` - Database user (default: postgres)
- `POSTGRES_PASSWORD` - Database password
- `POSTGRES_DB` - Database name (default: agent)
- `VECTOR_DB_USER` - Vector DB user (default: postgres)
- `VECTOR_DB_PASSWORD` - Vector DB password
- `VECTOR_DB_NAME` - Vector DB name (default: vector)

## Secret Management

### Development
- Store secrets in `.env` file (never commit this file)
- Use `.env.example` as a template
- Secrets are loaded using `pydantic-settings`

### Production
- Use environment variables or a secret management service
- Never commit `.env` files to version control
- Ensure `ENVIRONMENT=production` for production deployments
- Required: `OPENAI_API_KEY` must be set in production

## Troubleshooting

### Backend won't start
- Check if port 8000 is already in use
- Verify virtual environment is activated
- Ensure all dependencies are installed: `pip install -r backend/requirements-dev.txt`

### Frontend won't connect to backend
- Verify backend is running at http://localhost:8000
- Check `VITE_API_BASE_URL` in frontend environment
- Check browser console for CORS errors

### Docker Compose issues
- Ensure Docker daemon is running
- Check port conflicts (5432, 6432, 8000, 5173)
- Try `make down` followed by `make dev`

### Pre-commit hooks failing
- Run `make lint` to see specific issues
- Backend: Run `ruff check backend --fix` to auto-fix
- Frontend: Run `npm run lint` in frontend directory

## Next Steps

After setup, refer to:
- [Memory & RAG Guide](./Memory-RAG.md) - Learn about memory and retrieval features
- [Providers Guide](./Providers.md) - How to swap LLM providers
- [Observability Guide](./Observability.md) - Set up LangSmith tracing
- [Security Guide](./Security.md) - Security best practices
