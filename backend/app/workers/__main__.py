"""Worker entry point for running as a module.

Usage:
    python -m backend.app.workers
"""

import asyncio
import logging

from backend.app.workers.ingest_worker import main

if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Run worker
    asyncio.run(main())
