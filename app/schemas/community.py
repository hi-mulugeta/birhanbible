from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict

# ---------- Votes ----------


class VoteIn(BaseModel):
    vote: int = Field(..., ge=-1, le=1, description="-1 = downvote, +1 = upvote")


class VoteTally(BaseModel):
    commentary_id: int
    upvotes: int
    downvotes: int
    score: int  # upvotes - downvotes
    my_vote: int | None = None


# ---------- Comments ----------


class CommentCreate(BaseModel):
    content_am: str = Field(min_length=1, max_length=5000)
    parent_id: int | None = None


class CommentUpdate(BaseModel):
    content_am: str = Field(min_length=1, max_length=5000)


class CommentAuthor(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    display_name_am: str | None = None


class CommentOut(BaseModel):
    id: int
    verse_id: int
    parent_id: int | None = None
    author: CommentAuthor | None = None
    content_am: str
    is_hidden: bool
    is_mine: bool = False
    created_at: datetime
    updated_at: datetime
    reply_count: int = 0


class CommentAdminOut(CommentOut):
    """Same as CommentOut but includes moderator view flag."""

    moderated_by: str | None = None
