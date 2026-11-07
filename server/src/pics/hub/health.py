"""What the owner should know is wrong, asked once per visit. See docs/deploy.md."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from pics.hub.deps import get_storage
from pics.storage import Storage, StorageError

router = APIRouter(tags=["health"])


class Health(BaseModel):
    storage_ok: bool  # the hub can list its photos volume; False: originals, exports and decisions will fail


@router.get("/health")
def health(storage: Storage = Depends(get_storage)) -> Health:
    try:
        return Health(storage_ok=storage.can_list(storage.root))
    except StorageError:
        return Health(storage_ok=False)
