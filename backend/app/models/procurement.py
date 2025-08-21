from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field

class PR(BaseModel):
    id: Optional[str] = None
    code: str                     # <-- PR code like "PR0001"
    description: str
    created_by: Optional[str] = None
    status: str = "pending"
    created_at: str               # or datetime, but must match your backend (isoformat() is string)
    file_url: str                 # <-- link to the PDF
    
    # Procurement approval fields:
    procurement_approval: Optional[str] = None
    procurement_remarks: Optional[str] = None
    procurement_approved_by: Optional[str] = None
    procurement_approved_at: Optional[str] = None

    # Finance approval fields:
    quotation_amount: Optional[float] = None
    finance_approval: Optional[str] = None
    finance_remarks: Optional[str] = None
    finance_approved_by: Optional[str] = None
    finance_approved_at: Optional[str] = None

    # Order placement fields (new)
    po_number: Optional[str] = None
    order_date: Optional[str] = None
