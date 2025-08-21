from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class PR(BaseModel):
    code: str                   # PR code (e.g. "PR0001")
    description: str            # PR description
    status: str                 # PR status (e.g. "ordered", "pending", etc.)
    created_at: datetime        # Timestamp
    file_url: str               # Link to the attached PDF

    # Optionally, if you want to return a database ID:
    id: Optional[str] = None
