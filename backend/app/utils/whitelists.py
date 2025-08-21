# backend/app/utils/whitelists.py

from app.utils.dynamodb import dynamodb

users_table = dynamodb.Table('Users')

def assign_role(email: str) -> str:
    """
    Assign a user role by looking up the 'Users' table in DynamoDB.
    Returns one of: 'project', 'engineering', 'procurement', 'finance',
    'office_manager', or 'unauthorized'.
    """
    try:
        normalized_email = email.strip().lower()
        response = users_table.get_item(Key={"email": normalized_email})
        
        # 🟢 Debug log
        print(f"[DEBUG] assign_role lookup for {normalized_email}: {response}")
        
        user = response.get("Item")
        if user and "role" in user:
            role = user["role"].strip().lower().replace(" ", "_")
            print(f"[DEBUG] Found user {normalized_email} → role={role}")
            return role
        else:
            print(f"[DEBUG] No user or role found for {normalized_email}")
            return "unauthorized"
    except Exception as e:
        print(f"[ERROR] assign_role failed for {email}: {e}")
        return "unauthorized"
