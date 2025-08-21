from fastapi import APIRouter, Depends, HTTPException, Body, status, UploadFile, File, Form
from app.models.material_requisition import MR
from app.utils.jwt_utils import get_current_user
from typing import List
import uuid
from datetime import datetime
from decimal import Decimal
import traceback
import os

from app.utils.dynamodb import dynamodb
from boto3.dynamodb.conditions import Attr

router = APIRouter()
mr_table = dynamodb.Table('MRTable')
pr_table = dynamodb.Table('PRTable')

# --- Standard JSON MR Creation (compatible with old frontend) ---
@router.post("/mr", response_model=MR)
def create_mr(mr: MR, user=Depends(get_current_user)):
    if user["role"] != "engineering":
        raise HTTPException(status_code=403, detail="Only engineering team can submit MR")
    pr_resp = pr_table.get_item(Key={"id": mr.pr_id})
    pr = pr_resp.get("Item")
    if not pr:
        raise HTTPException(status_code=404, detail="PR not found for this MR")

    mr_id = str(uuid.uuid4())
    mr.id = mr_id
    mr.created_by = user["email"]
    mr.created_at = datetime.utcnow().isoformat()
    mr.status = "pending_procurement_approval"
    item = mr.dict()
    for k, v in item.items():
        if isinstance(v, float):
            item[k] = Decimal(str(v))
    try:
        mr_table.put_item(Item=item)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error saving MR: {str(e)}")
    
    pr["status"] = "pending_procurement_approval"
    try:
        pr_table.put_item(Item=pr)
    except Exception as e:
        print("[Warning] Could not update PR status:", e)
    return mr

# --- MR Upload (Engineering uploads PDF for MR) ---
@router.post("/mr/upload")
async def upload_mr(
    pr_id: str = Form(...),
    file: UploadFile = File(...),
    user=Depends(get_current_user)
):
    if user["role"] != "engineering":
        raise HTTPException(status_code=403, detail="Only engineering team can upload MR")

    save_folder = "./uploads/mr"
    os.makedirs(save_folder, exist_ok=True)
    filename = f"{pr_id}_{uuid.uuid4()}.pdf"
    file_path = os.path.join(save_folder, filename)
    with open(file_path, "wb") as f:
        f.write(await file.read())
    file_url = f"/static/mr/{filename}"

    mr_id = str(uuid.uuid4())
    item = {
        "id": mr_id,
        "pr_id": pr_id,
        "created_by": user["email"],
        "created_at": datetime.utcnow().isoformat(),
        "status": "pending_procurement_approval",
        "file_url": file_url,
        "items": [],
        "procurement_remarks": None,
        "procurement_approved_by": None,
        "procurement_approved_at": None,
        "quotation_amount": None
    }
    try:
        mr_table.put_item(Item=item)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error saving MR: {str(e)}")

    pr_resp = pr_table.get_item(Key={"id": pr_id})
    pr = pr_resp.get("Item")
    if pr:
        pr["status"] = "pending_procurement_approval"
        pr_table.put_item(Item=pr)
    return {"message": "MR uploaded", "mr_id": mr_id, "file_url": file_url}

# --- PROCUREMENT APPROVAL OF MR ---
@router.post("/mr/{mr_id}/procurement-approve", response_model=MR)
def procurement_approve_mr(
    mr_id: str,
    decision: str = Body(..., embed=True),
    remarks: str = Body("", embed=True),
    user=Depends(get_current_user)
):
    if user["role"] != "procurement":
        raise HTTPException(status_code=403, detail="Only procurement team can approve/reject MR")
    mr_resp = mr_table.get_item(Key={"id": mr_id})
    mr = mr_resp.get("Item")
    if not mr:
        raise HTTPException(status_code=404, detail="MR not found")
    if decision not in ["approved", "rejected"]:
        raise HTTPException(status_code=400, detail="Decision must be 'approved' or 'rejected'")
    
    mr["status"] = decision
    mr["procurement_remarks"] = remarks
    mr["procurement_approved_by"] = user["email"]
    mr["procurement_approved_at"] = datetime.utcnow().isoformat()
    
    try:
        mr_table.put_item(Item=mr)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error updating MR: {str(e)}")

    pr_resp = pr_table.get_item(Key={"id": mr["pr_id"]})
    pr = pr_resp.get("Item")
    if pr:
        pr["status"] = "approved" if decision == "approved" else "Rejected By Procurement Team"
        try:
            pr_table.put_item(Item=pr)
        except Exception as e:
            print("[Warning] Could not update PR status:", e)
    return mr

# --- ISSUE QUOTATION ---
@router.post("/mr/{mr_id}/issue-quotation")
async def issue_quotation(
    mr_id: str,
    amount: float = Form(...),
    file: UploadFile = File(...),
    user=Depends(get_current_user)
):
    if user["role"] != "procurement":
        raise HTTPException(status_code=403, detail="Only procurement team can issue quotations")
    
    mr_resp = mr_table.get_item(Key={"id": mr_id})
    mr = mr_resp.get("Item")
    if not mr:
        raise HTTPException(status_code=404, detail="MR not found")
    if mr["status"] != "approved":
        raise HTTPException(status_code=400, detail="Only approved MRs can have quotations issued")

    # Save file locally (optional: handle file if needed)
    mr["quotation_amount"] = Decimal(str(amount))
    if amount > 20000:
        mr["status"] = "pending_finance_approval"
    else:
        mr["status"] = "pending_order"

    try:
        mr_table.put_item(Item=mr)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error updating MR: {str(e)}")

    pr_resp = pr_table.get_item(Key={"id": mr["pr_id"]})
    pr = pr_resp.get("Item")
    if pr:
        pr["status"] = mr["status"]
        pr["quotation_amount"] = Decimal(str(amount))
        try:
            pr_table.put_item(Item=pr)
        except Exception as e:
            print("[Warning] Could not update PR status:", e)
    return mr

# --- FINANCE APPROVAL OF MR ---
@router.post("/mr/{mr_id}/finance-approve", response_model=MR)
def finance_approve_mr(
    mr_id: str,
    decision: str = Body(..., embed=True),
    remarks: str = Body("", embed=True),
    user=Depends(get_current_user)
):
    if user["role"] != "finance":
        raise HTTPException(status_code=403, detail="Only finance team can approve/reject MRs")

    mr_resp = mr_table.get_item(Key={"id": mr_id})
    mr = mr_resp.get("Item")
    if not mr:
        raise HTTPException(status_code=404, detail="MR not found")
    if mr.get("status") != "pending_finance_approval":
        raise HTTPException(status_code=400, detail="MR is not pending finance approval")
    if decision not in ["approved", "rejected"]:
        raise HTTPException(status_code=400, detail="Decision must be 'approved' or 'rejected'")

    mr["finance_approval"] = decision
    mr["finance_remarks"] = remarks
    mr["finance_approved_by"] = user["email"]
    mr["finance_approved_at"] = datetime.utcnow().isoformat()
    mr["status"] = "pending_order" if decision == "approved" else "rejected_by_finance"

    try:
        mr_table.put_item(Item=mr)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error updating MR: {str(e)}")

    pr_resp = pr_table.get_item(Key={"id": mr["pr_id"]})
    pr = pr_resp.get("Item")
    if pr:
        pr["status"] = mr["status"]
        try:
            pr_table.put_item(Item=pr)
        except Exception as e:
            print("[Warning] Could not update PR status:", e)

    return mr

# --- LIST MRs (with MR and PR PDF URLs) ---
@router.get("/mr", response_model=List[MR])
def list_mrs(user=Depends(get_current_user)):
    if user["role"] == "engineering":
        resp = mr_table.scan(FilterExpression=Attr("created_by").eq(user["email"]))
    elif user["role"] in ["procurement", "finance"]:
        resp = mr_table.scan()
    else:
        raise HTTPException(status_code=403, detail="Not allowed to view MRs")

    mrs = resp.get("Items", [])

    for mr in mrs:
        mr["mr_pdf_url"] = mr.get("file_url") or None

        pr_id = mr.get("pr_id")
        if pr_id:
            pr_resp = pr_table.get_item(Key={"id": pr_id})
            pr = pr_resp.get("Item")
            mr["pr_pdf_url"] = pr.get("file_url") if pr and "file_url" in pr else None
            mr["pr_code"] = pr.get("code") if pr and "code" in pr else None
        else:
            mr["pr_pdf_url"] = None
            mr["pr_code"] = None

    return mrs

# --- GET MR BY ID ---
@router.get("/mr/{mr_id}", response_model=MR)
def get_mr_by_id(mr_id: str, user=Depends(get_current_user)):
    resp = mr_table.get_item(Key={"id": mr_id})
    mr = resp.get("Item")
    if not mr:
        raise HTTPException(status_code=404, detail="MR not found")
    return mr

# --- DELETE MR (Admin Only) ---
@router.delete("/mr/{mr_id}", status_code=204)
def delete_mr(mr_id: str, user=Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Only admin can delete MRs")
    mr_table.delete_item(Key={"id": mr_id})
    return None
