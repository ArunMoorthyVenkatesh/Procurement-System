from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Body, Query
from app.models.procurement import PR
from app.utils.jwt_utils import get_current_user
from typing import List, Optional
import uuid
from datetime import datetime
from app.utils.dynamodb import dynamodb
from boto3.dynamodb.conditions import Attr
import os
import traceback

router = APIRouter()
pr_table = dynamodb.Table('PRTable')  # DynamoDB table, partition key: 'id' (string)
mr_table = dynamodb.Table('MRTable')  # For attaching MR PDF

# --- Sequential PR Code Generation ---
def generate_next_pr_code():
    resp = pr_table.scan(ProjectionExpression="code")
    codes = [
        int(item['code'][2:])
        for item in resp['Items']
        if 'code' in item and item['code'].startswith('PR') and item['code'][2:].isdigit()
    ]
    next_num = max(codes, default=0) + 1
    return f"PR{next_num:04d}"

# --- PR Submission (Project Role Only, with File Upload) ---
@router.post("/pr", response_model=PR)
async def submit_pr(
    description: str = Form(...),
    file: UploadFile = File(...),
    user=Depends(get_current_user)
):
    if user["role"] != "project":
        raise HTTPException(status_code=403, detail="Only project team can submit PR")

    # Generate sequential PR code
    pr_code = generate_next_pr_code()

    # Save file locally
    filename = f"{pr_code}.pdf"
    save_folder = "./uploads/pr"
    os.makedirs(save_folder, exist_ok=True)
    filepath = os.path.join(save_folder, filename)
    with open(filepath, "wb") as f:
        f.write(await file.read())
    file_url = f"/static/pr/{filename}"

    pr_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    item = {
        "id": pr_id,
        "code": pr_code,
        "description": description,
        "status": "pending_engineering_mr",
        "created_by": user["email"],
        "created_at": now,
        "file_url": file_url
    }
    try:
        pr_table.put_item(Item=item)
        print(f"[PR] Created: {item}")
        return item
    except Exception as e:
        print("[PR][ERROR] Saving PR:", e)
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error saving PR: {str(e)}")

# --- List PRs (Role-Based, Optional Status Filter) ---
@router.get("/pr", response_model=List[PR])
def list_prs(
    status: Optional[str] = Query(None, description="Status filter"),
    user=Depends(get_current_user)
):
    try:
        if user["role"] == "project":
            resp = pr_table.scan(
                FilterExpression=Attr("created_by").eq(user["email"])
            )
            items = resp["Items"]
        else:
            if status:
                resp = pr_table.scan(
                    FilterExpression=Attr("status").eq(status)
                )
                items = resp["Items"]
            else:
                resp = pr_table.scan()
                items = resp["Items"]

        # --------- ATTACH PDF LINKS HERE -----------
        for pr in items:
            # PR PDF link
            pr["pr_pdf_url"] = pr.get("file_url") or None

            # Attach MR PDF link (first MR matching this PR, or None)
            mr_pdf_url = None
            mrs = mr_table.scan(
                FilterExpression=Attr("pr_id").eq(pr["id"])
            ).get("Items", [])
            if mrs and "file_url" in mrs[0]:
                mr_pdf_url = mrs[0]["file_url"]
            pr["mr_pdf_url"] = mr_pdf_url
        # --------------------------------------------

        print(f"[PR] Listed PRs for {user['role']} (count: {len(items)})")
        return items
    except Exception as e:
        print("[PR][ERROR] Reading PRs:", e)
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error reading PRs: {str(e)}")

# --- Procurement Approval ---
@router.post("/pr/{pr_id}/procurement-approve", response_model=PR)
def procurement_approve(
    pr_id: str,
    decision: str = Body(..., embed=True),
    remarks: str = Body("", embed=True),
    quotation_amount: float = Body(None, embed=True),
    user=Depends(get_current_user)
):
    if user["role"] != "procurement":
        raise HTTPException(status_code=403, detail="Only procurement can approve/reject PRs")

    resp = pr_table.get_item(Key={"id": pr_id})
    pr = resp.get("Item")
    if not pr:
        raise HTTPException(status_code=404, detail="PR not found")
    if decision not in ["approved", "rejected"]:
        raise HTTPException(status_code=400, detail="Decision must be 'approved' or 'rejected'")

    pr["procurement_approval"] = decision
    pr["procurement_remarks"] = remarks
    pr["procurement_approved_by"] = user["email"]
    pr["procurement_approved_at"] = datetime.utcnow().isoformat()
    if quotation_amount is not None:
        pr["quotation_amount"] = float(quotation_amount)

    if decision == "approved":
        if pr.get("quotation_amount") is not None and pr["quotation_amount"] >= 20000:
            pr["status"] = "pending_finance_approval"
        else:
            pr["status"] = "pending_order"
    else:
        pr["status"] = "rejected"

    try:
        pr_table.put_item(Item=pr)
        print(f"[PR] Procurement approval: {pr}")
        return pr
    except Exception as e:
        print("[PR][ERROR] Updating PR (procurement approval):", e)
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error updating PR: {str(e)}")

# --- Finance Approval ---
@router.post("/pr/{pr_id}/finance-approve", response_model=PR)
def finance_approve(
    pr_id: str,
    decision: str = Body(..., embed=True),
    remarks: str = Body("", embed=True),
    quotation_amount: float = Body(None, embed=True),
    user=Depends(get_current_user)
):
    if user["role"] != "finance":
        raise HTTPException(status_code=403, detail="Only finance team can approve/reject PRs")

    resp = pr_table.get_item(Key={"id": pr_id})
    pr = resp.get("Item")
    if not pr:
        raise HTTPException(status_code=404, detail="PR not found")
    if pr.get("status") != "pending_finance_approval":
        raise HTTPException(status_code=400, detail="Finance approval not required at this stage.")
    if decision not in ["approved", "rejected"]:
        raise HTTPException(status_code=400, detail="Decision must be 'approved' or 'rejected'")

    if quotation_amount is not None:
        pr["quotation_amount"] = float(quotation_amount)

    pr["finance_approval"] = decision
    pr["finance_remarks"] = remarks
    pr["finance_approved_by"] = user["email"]
    pr["finance_approved_at"] = datetime.utcnow().isoformat()

    if decision == "approved":
        pr["status"] = "pending_order"
    else:
        pr["status"] = "Rejected By Finance Team"

    try:
        pr_table.put_item(Item=pr)
        print(f"[PR] Finance approval: {pr}")
        return pr
    except Exception as e:
        print("[PR][ERROR] Updating PR (finance approval):", e)
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error updating PR: {str(e)}")

# --- Office Manager: Place Order ---
@router.post("/pr/{pr_id}/place-order", response_model=PR)
def place_order(
    pr_id: str,
    po_number: str = Body(..., embed=True),
    order_date: str = Body(..., embed=True),
    user=Depends(get_current_user)
):
    if user["role"] != "office_manager":
        raise HTTPException(status_code=403, detail="Only office manager can place orders")

    resp = pr_table.get_item(Key={"id": pr_id})
    pr = resp.get("Item")
    if not pr:
        raise HTTPException(status_code=404, detail="PR not found")
    if pr.get("status") != "pending_order":
        raise HTTPException(status_code=400, detail="PR not ready for ordering (pending approvals?)")

    pr["status"] = "ordered"
    pr["po_number"] = po_number
    pr["order_date"] = order_date

    print(f"[DEBUG] About to update PR to 'ordered': {pr}")

    try:
        pr_table.put_item(Item=pr)
        print(f"[PR] Order placed: {pr}")
        return pr
    except Exception as e:
        print("[PR][ERROR] Updating PR (order):", e)
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error updating PR: {str(e)}")
