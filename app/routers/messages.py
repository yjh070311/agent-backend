"""消息的分页查询（需登录且仅可访问当前用户自己的会话）。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Message, User
from app.routers.conversations import get_owned_conversation
from app.schemas.message import MessageOut
from app.utils.deps import get_current_user
from app.utils.response import ApiResponse, PaginatedData

router = APIRouter(prefix="/conversation", tags=["消息"])


@router.get(
    "/{conversation_id}/messages",
    response_model=ApiResponse[PaginatedData[MessageOut]],
)
async def list_message(
    conversation_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[PaginatedData[MessageOut]]:
    get_owned_conversation(conversation_id, user, db)

    base = db.query(Message).filter(Message.conversation_id == conversation_id)
    items = (
        base.order_by(Message.created_at.asc())
        .limit(limit)
        .offset(offset)
        .all()
    )

    return ApiResponse.success(
        data=PaginatedData(
            items=[MessageOut.model_validate(item) for item in items],
            total=base.count(),
            limit=limit,
            offset=offset,
        )
    )