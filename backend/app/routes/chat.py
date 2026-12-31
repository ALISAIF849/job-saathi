from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.services.chatbot import get_chatbot_response
from app.services.rate_limit import per_user

router = APIRouter(tags=["Advisor"])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: Optional[List[ChatMessage]] = Field(default=[], max_length=40)
    context: Optional[str] = Field(default=None, max_length=4000)  # a short profile of the student's resume


class ChatResponse(BaseModel):
    response: str
    success: bool


@router.post("/chat", response_model=ChatResponse)
def chat_with_bot(request: ChatRequest, user: Dict = Depends(per_user("chat", 40, 3600))):
    """Career advisor chat."""
    history = [{"role": message.role, "content": message.content} for message in request.history or []]
    reply = get_chatbot_response(user_message=request.message, chat_history=history, context=request.context)
    return ChatResponse(response=reply, success=True)
