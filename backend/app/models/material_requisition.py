from pydantic import BaseModel, Field
from datetime import datetime
from typing import List, Optional

class MaterialItem(BaseModel):
    name: str
    quantity: int
    unit: Optional[str] = None
    spec: Optional[str] = None

class MR(BaseModel):
    id: Optional[str] = None
    pr_id: str
    items: List[MaterialItem]
    created_by: Optional[str] = None
    status: str = "pending"
    created_at: datetime = Field(default_factory=datetime.utcnow)

    procurement_remarks: Optional[str] = None
    procurement_approved_by: Optional[str] = None
    procurement_approved_at: Optional[datetime] = None

    quotation_amount: Optional[float] = None  # For future quotation feature

    # === Add these for PDF URLs ===
    mr_pdf_url: Optional[str] = None      # Link to MR PDF file
    pr_pdf_url: Optional[str] = None      # Link to PR PDF file
