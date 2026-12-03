
from getpass import getpass
from sqlmodel import Session, select

from app.database.connection import engine
from app.models.user import User
from app.core.auth_security import hash_password


def reset_password():
    if engine is None:
        print("Database is not configured.")
        return

    with Session(engine) as session:
        user = session.exec(
            select(User).where(User.username == "crmadmin")
        ).first()

        if user is None:
            print("crmadmin account not found.")
            return

        if not user.is_active:
            print("Account is inactive. No changes made.")
            return

        print(f"Account found: {user.username} (ID: {user.id})")

        password = input(
            "Enter NEW password (minimum 12 characters): "
        )
        confirmation = input("Confirm NEW password: ")

        if len(password) < 12:
            print("Password must contain at least 12 characters.")
            return

        if password != confirmation:
            print("Passwords do not match.")
            return

        user.hashed_password = hash_password(password)

        session.add(user)
        session.commit()

        print("\nPassword successfully reset!")
        print("Existing account and CRM records are preserved.")


if __name__ == "__main__":
    reset_password()
