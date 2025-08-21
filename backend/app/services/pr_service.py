# app/services/pr_service.py

from app.models.procurement import PR
from typing import Dict

PR_STORE: Dict[str, PR] = {}
