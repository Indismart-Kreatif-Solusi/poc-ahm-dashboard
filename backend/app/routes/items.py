from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.database import get_session
from app.models import Item, ItemCreate

# Sama seperti express.Router()
router = APIRouter(prefix="/items", tags=["items"])


@router.get("/")
def list_items(db: Session = Depends(get_session)) -> list[Item]:
    return list(db.exec(select(Item)).all())


@router.get("/{item_id}")
def get_item(item_id: int, db: Session = Depends(get_session)) -> Item:
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item tidak ditemukan")
    return item


@router.post("/", status_code=201)
def create_item(data: ItemCreate, db: Session = Depends(get_session)) -> Item:
    item = Item.model_validate(data)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.put("/{item_id}")
def update_item(item_id: int, data: ItemCreate, db: Session = Depends(get_session)) -> Item:
    item = get_item(item_id, db)
    item.sqlmodel_update(data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_session)) -> None:
    item = get_item(item_id, db)
    db.delete(item)
    db.commit()
