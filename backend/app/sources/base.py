from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Optional
from sqlalchemy.orm import Session

from backend.app.schemas.job import JobImportItem
from backend.app.models.source_health import SourceHealth
from backend.app.utils.logger import logger

class BaseJobSource(ABC):
    """
    Abstract base class for all job sources (ATS APIs, scrapers, search connectors).
    Provides structured error tracking and source health recording.
    """
    source_name: str = "base"
    is_official_api: bool = False

    @abstractmethod
    def fetch_jobs(
        self,
        keywords: List[str],
        locations: Optional[List[str]] = None,
        results_wanted: int = 25,
        hours_old: Optional[int] = None
    ) -> List[JobImportItem]:
        """Fetch jobs matching given criteria."""
        pass

    def record_attempt(
        self,
        db: Session,
        success: bool,
        error_message: Optional[str] = None
    ) -> None:
        """Records run statistics and updates health state in the database."""
        try:
            health = db.get(SourceHealth, self.source_name)
            now = datetime.utcnow()

            if not health:
                health = SourceHealth(
                    source_name=self.source_name,
                    total_attempts=0,
                    successful_runs=0,
                    failed_runs=0,
                    consecutive_failures=0,
                    status="healthy"
                )
                db.add(health)

            health.total_attempts += 1
            health.last_attempt_at = now

            if success:
                health.successful_runs += 1
                health.consecutive_failures = 0
                health.last_success_at = now
                health.status = "healthy"
            else:
                health.failed_runs += 1
                health.consecutive_failures += 1
                health.last_error = error_message[:500] if error_message else "Unknown error"
                health.last_error_at = now
                if health.consecutive_failures >= 3:
                    health.status = "failing"
                else:
                    health.status = "degraded"

            db.commit()
        except Exception as e:
            logger.warning(f"Failed to record source health for {self.source_name}: {e}")
            db.rollback()
