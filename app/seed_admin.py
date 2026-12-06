"""Create or promote the local store administrator account."""

from getpass import getpass

from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import User
from app.security import hash_password, verify_password


def main() -> None:
    Base.metadata.create_all(bind=engine)
    email = input("Administrator email: ").strip().lower()
    password = getpass("Administrator password (at least 12 characters): ")
    if len(password) < 12:
        raise SystemExit("Use a password with at least 12 characters.")

    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            confirmation = getpass("Repeat the password: ")
            if password != confirmation:
                raise SystemExit("The passwords did not match.")
            user = User(email=email, password_hash=hash_password(password), is_admin=True)
            db.add(user)
        else:
            if not verify_password(password, user.password_hash):
                raise SystemExit("That email already exists. Enter its current password to promote it.")
            user.is_admin = True
        db.commit()
        print(f"Administrator ready for {email}. Use this account to sign in at /docs.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
