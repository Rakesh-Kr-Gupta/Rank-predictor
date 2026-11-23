"""Import every model so SQLAlchemy metadata (and Alembic autogenerate) sees all tables."""
from app.models.identity import *  # noqa: F401,F403
from app.models.admission import *  # noqa: F401,F403
from app.models.student import *  # noqa: F401,F403
from app.models.commerce import *  # noqa: F401,F403
from app.models.platform import *  # noqa: F401,F403
from app.core.db import Base  # noqa: F401
