from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from google.oauth2 import id_token
from google.auth.transport import requests as grequests
import os

from app.utils.whitelists import assign_role
from app.utils.jwt_utils import create_access_token

router = APIRouter()

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_OAUTH_CLIENT_ID")

class TokenData(BaseModel):
    token: str

@router.post("/verify-google")
async def verify_google_token(data: TokenData, request: Request):
    try:
        # 🟢 Debug logs
        print("[DEBUG] Using GOOGLE_CLIENT_ID:", GOOGLE_CLIENT_ID)
        print("[DEBUG] Received token (truncated):", data.token[:30], "...")

        # Verify Google token
        idinfo = id_token.verify_oauth2_token(
            data.token,
            grequests.Request(),
            GOOGLE_CLIENT_ID
        )

        email = idinfo["email"]
        name = idinfo.get("name")
        picture = idinfo.get("picture")
        google_id = idinfo["sub"]
        domain = idinfo.get("hd")

        print(f"[DEBUG] Google token verified → email={email}, domain={domain}")

        # Assign role from DynamoDB
        role = assign_role(email)
        if role == "unauthorized":
            print(f"[DEBUG] Email {email} not authorized (no role in DB).")
            raise HTTPException(status_code=403, detail="Email not authorized")

        # Issue JWT token with user info + role
        access_token = create_access_token({
            "email": email,
            "name": name,
            "picture": picture,
            "google_id": google_id,
            "role": role
        })

        print(f"[DEBUG] User {email} assigned role={role}, JWT issued.")

        return {
            "access_token": access_token,
            "token_type": "bearer",
            "email": email,
            "name": name,
            "picture": picture,
            "google_id": google_id,
            "role": role,
            "status": "success"
        }

    except Exception as e:
        print(f"[ERROR] Google login verification failed: {e}")
        raise HTTPException(status_code=401, detail=f"Invalid token: {str(e)}")
