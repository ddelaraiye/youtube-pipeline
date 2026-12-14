"""ID generation - DATA_MODEL §1: prefixed, opaque, never reused."""
import uuid


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"
