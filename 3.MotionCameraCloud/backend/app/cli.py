"""Admin command line, run inside the backend container.

    docker compose exec backend python -m app.cli create-user --username admin --role admin
    docker compose exec backend python -m app.cli unlock --username admin
    docker compose exec backend python -m app.cli delete-user --username someone
    docker compose exec backend python -m app.cli create-device --name pi-zero
    docker compose exec backend python -m app.cli list-devices
    docker compose exec backend python -m app.cli revoke-device --name pi-zero
    docker compose exec backend python -m app.cli rotate-device-key --name pi-zero

The password is prompted for (never passed as an argument, so it doesn't end
up in shell history or the process list). If stdin is not a terminal, it is
read from the first line of stdin.
"""
import argparse
import asyncio
import getpass
import re
import secrets
import sys

from pydantic import ValidationError
from sqlalchemy import select

from .audit import audit
from .db import SessionLocal, engine
from .models import Device, User
from .schemas import UserCreateIn
from .security import hash_password, hash_token


def _read_password() -> str:
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\r\n")
    first = getpass.getpass("Password (min 12 characters): ")
    if getpass.getpass("Repeat password: ") != first:
        sys.exit("Passwords do not match.")
    return first


async def _create_user(username: str, role: str) -> None:
    try:
        data = UserCreateIn(username=username, password=_read_password(), role=role)
    except ValidationError as e:
        sys.exit("Invalid input:\n" + "\n".join(f"  - {err['msg']}" for err in e.errors()))

    async with SessionLocal() as db:
        name = data.username.lower()
        if (await db.execute(select(User.id).where(User.username == name))).first():
            sys.exit(f"User '{name}' already exists.")
        user = User(username=name, password_hash=hash_password(data.password), role=data.role)
        db.add(user)
        await db.flush()
        audit(db, "user_created_cli", user_id=user.id, detail=f"{name} ({data.role})")
        await db.commit()
    print(f"Created {data.role} user '{name}'.")


async def _find(db, username: str) -> User:
    user = (await db.execute(
        select(User).where(User.username == username.lower()))).scalar_one_or_none()
    if user is None:
        sys.exit(f"User '{username}' not found.")
    return user


async def _unlock(username: str) -> None:
    async with SessionLocal() as db:
        user = await _find(db, username)
        user.failed_logins = 0
        user.locked_until = None
        audit(db, "user_unlocked_cli", user_id=user.id)
        await db.commit()
    print(f"Unlocked '{user.username}'.")


async def _delete_user(username: str) -> None:
    async with SessionLocal() as db:
        user = await _find(db, username)
        name = user.username
        await db.delete(user)
        audit(db, "user_deleted_cli", detail=name)
        await db.commit()
    print(f"Deleted '{name}'.")


async def _create_device(name: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]{2,64}", name):
        sys.exit("Device name: 2-64 letters, digits, '_', '.', '-'.")
    key = "mcd_" + secrets.token_urlsafe(32)
    async with SessionLocal() as db:
        if (await db.execute(select(Device.id).where(Device.name == name))).first():
            sys.exit(f"Device '{name}' already exists.")
        device = Device(name=name, key_hash=hash_token(key))
        db.add(device)
        await db.flush()
        audit(db, "device_created_cli", detail=name)
        await db.commit()
    print(f"Created device '{name}'.")
    print("API key (shown ONCE - store it on the Pi, it cannot be recovered):")
    print(key)


async def _list_devices() -> None:
    async with SessionLocal() as db:
        devices = (await db.execute(select(Device).order_by(Device.created_at))).scalars().all()
    if not devices:
        print("No devices.")
    for d in devices:
        seen = d.last_seen_at.strftime("%Y-%m-%d %H:%M") if d.last_seen_at else "never"
        print(f"{d.name:<24} {'active' if d.is_active else 'REVOKED':<8} last seen: {seen}")


async def _revoke_device(name: str) -> None:
    async with SessionLocal() as db:
        device = (await db.execute(
            select(Device).where(Device.name == name))).scalar_one_or_none()
        if device is None:
            sys.exit(f"Device '{name}' not found.")
        device.is_active = False
        audit(db, "device_revoked_cli", detail=name)
        await db.commit()
    print(f"Revoked '{name}'. Its key no longer works; existing media is kept.")


async def _rotate_device_key(name: str) -> None:
    """Issue a new key (e.g. the old one was lost). The old key stops working at once."""
    key = "mcd_" + secrets.token_urlsafe(32)
    async with SessionLocal() as db:
        device = (await db.execute(
            select(Device).where(Device.name == name))).scalar_one_or_none()
        if device is None:
            sys.exit(f"Device '{name}' not found.")
        device.key_hash = hash_token(key)
        device.is_active = True
        audit(db, "device_key_rotated_cli", detail=name)
        await db.commit()
    print(f"New key for '{name}'. The previous key no longer works.")
    print("API key (shown ONCE - store it on the Pi, it cannot be recovered):")
    print(key)


async def _main(args: argparse.Namespace) -> None:
    try:
        if args.command == "create-user":
            await _create_user(args.username, args.role)
        elif args.command == "unlock":
            await _unlock(args.username)
        elif args.command == "delete-user":
            await _delete_user(args.username)
        elif args.command == "create-device":
            await _create_device(args.name)
        elif args.command == "list-devices":
            await _list_devices()
        elif args.command == "revoke-device":
            await _revoke_device(args.name)
        elif args.command == "rotate-device-key":
            await _rotate_device_key(args.name)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("create-user", help="Create a user (prompts for password)")
    p.add_argument("--username", required=True)
    p.add_argument("--role", choices=["admin", "viewer"], default="viewer")

    sub.add_parser("unlock", help="Clear a login lockout").add_argument("--username", required=True)
    sub.add_parser("delete-user", help="Delete a user").add_argument("--username", required=True)

    sub.add_parser("create-device", help="Register a camera, print its API key").add_argument(
        "--name", required=True)
    sub.add_parser("list-devices", help="List cameras")
    sub.add_parser("revoke-device", help="Disable a camera's key").add_argument(
        "--name", required=True)
    sub.add_parser("rotate-device-key", help="Replace a camera's key, print the new one").add_argument(
        "--name", required=True)

    asyncio.run(_main(parser.parse_args()))


if __name__ == "__main__":
    main()
