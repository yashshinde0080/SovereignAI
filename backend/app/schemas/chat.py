"""Chat Schemas"""
import time
from typing import List, Optional, Dict, Any, Union, Literal
from pydantic import BaseModel, Field, model_validator


class ImageURL(BaseModel):
    """OpenAI-compatible image URL"""
    url: str = Field(..., max_length=15 * 1024 * 1024)
    detail: Literal["auto", "low", "high"] = "auto"


class ContentPart(BaseModel):
    """Multimodal content part - text or image"""
    type: Literal["text", "image_url"]
    text: Optional[str] = None
    image_url: Optional[ImageURL] = None

    @model_validator(mode="after")
    def validate_content(self):
        if self.type == "text" and self.text is None:
            raise ValueError("Text content parts require text")
        if self.type == "image_url" and self.image_url is None:
            raise ValueError("Image content parts require image_url")
        return self


class Message(BaseModel):
    role: str = Field(..., description="Role: system, user, or assistant")
    content: Union[str, List[ContentPart]] = Field(..., description="Message content (text or multimodal)")


class ChatRequest(BaseModel):
    messages: List[Message]
    model: Optional[str] = None
    # Saved custom agent to answer as. Resolved and validated server-side —
    # the client never supplies the instructions itself.
    agent_id: Optional[str] = None
    # Mirrors GeneralSettings.max_tokens (le=32768). Capping the request lower
    # than the saved setting turned a valid config into an HTTP 422.
    max_tokens: int = Field(default=512, ge=1, le=32768)
    temperature: float = Field(default=0.7, ge=0, le=2)
    top_p: float = Field(default=0.9, ge=0, le=1)
    stream: bool = False
    use_rag: bool = False
    # IDs returned by POST /v1/files; their extracted text is injected into
    # the prompt (small files inline, large files through the RAG pipeline).
    file_ids: Optional[List[str]] = None


class Choice(BaseModel):
    index: int
    message: Optional[Dict[str, Any]] = None
    delta: Optional[Dict[str, Any]] = None
    finish_reason: Optional[str] = None


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int = Field(default_factory=lambda: int(time.time()))
    model: str
    choices: List[Dict[str, Any]]
    usage: Dict[str, int]


class StreamChunk(BaseModel):
    id: str
    object: str = "chat.completion.chunk"
    created: int = Field(default_factory=lambda: int(time.time()))
    choices: List[Dict[str, Any]]