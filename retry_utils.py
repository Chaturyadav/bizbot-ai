import time
import random
import logging
import config

logger = logging.getLogger(__name__)

def execute_with_retry(func, *args, **kwargs):
    """
    Executes a function, retrying on transient errors with exponential backoff.
    Bypasses retries on permanent errors (such as 4xx HTTP responses, authentication errors).
    """
    delay = config.RETRY_INITIAL_DELAY
    for attempt in range(config.MAX_RETRIES + 1):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            err_str = str(e).lower()
            
            # Identify typical permanent errors (4xx, auth, validation errors)
            is_permanent = any(
                term in err_str for term in [
                    "400", "401", "403", "404", "credential", 
                    "validation", "unauthorized", "not found"
                ]
            )
            
            if is_permanent:
                logger.error(f"Permanent error detected. Bypassing retries. Error: {e}")
                raise e
                
            if attempt >= config.MAX_RETRIES:
                logger.error(f"Max retries exhausted ({config.MAX_RETRIES}). Final exception: {e}")
                raise e
                
            # Transient error: apply exponential backoff + jitter
            sleep_time = (delay * (config.RETRY_BACKOFF_FACTOR ** attempt)) + random.uniform(0, 0.2)
            logger.warning(
                f"Transient error detected: {e}. Retrying in {sleep_time:.2f}s... "
                f"(Attempt {attempt + 1}/{config.MAX_RETRIES})"
            )
            time.sleep(sleep_time)
