from sqlmodel import Session, col, select

from app.models.master import Area


def list_areas(session: Session) -> list[Area]:
    return list(session.exec(select(Area).order_by(col(Area.sort_order))).all())
