"""
Promote a user to a role.

Run:
    python -m scripts.make_admin user@example.com
    python -m scripts.make_admin user@example.com contributor
    python -m scripts.make_admin user@example.com admin
"""
import sys
from app.db.session import SessionLocal
from app.models.user import User


VALID_ROLES = ("reader", "contributor", "admin")


def promote(email: str, role: str = "admin") -> None:
    if role not in VALID_ROLES:
        print(f"❌ Invalid role: {role}. Must be one of {VALID_ROLES}")
        return

    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=email).first()
        if not user:
            print(f"❌ No user with email: {email}")
            return

        old = user.role
        user.role = role
        db.commit()
        print(f"✅ {email}: {old} → {role}")
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m scripts.make_admin <email> [reader|contributor|admin]")
        sys.exit(1)
    role = sys.argv[2] if len(sys.argv) > 2 else "admin"
    promote(sys.argv[1], role)