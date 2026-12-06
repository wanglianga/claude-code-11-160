"""片场连续性系统的数据模型。

设计要点：
- 剧情场次(Scene)按 story_order 表达故事先后；拍摄日(ShootDay)的 date 与故事顺序无关。
- 场次下可有多个剧情状态(StoryState，如伤前/伤后)；连续性要求(Requirement)绑定具体状态。
- 镜头(Shot)明确属于某个场次 + 某个剧情状态；条次(Take)由每次开/停机独立产生，只追加不改写。
- 确认(Confirmation)属于某个拍摄日（今天的实际布置），不跨日沿用；变化登记(SetupChange)
  驱动确认失效与传播；例外(ContinuityException)精确到 镜头×要求。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now()


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(64))
    # ad=导演助理 director=导演 script=场记 wardrobe=服装造型 props=道具
    role: Mapped[str] = mapped_column(String(32), index=True)
    dept: Mapped[str | None] = mapped_column(String(32), nullable=True)
    password_salt: Mapped[str] = mapped_column(String(64))
    password_hash: Mapped[str] = mapped_column(String(128))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    tokens: Mapped[list["AuthToken"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class AuthToken(Base):
    __tablename__ = "auth_tokens"

    token: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime)

    user: Mapped[User] = relationship(back_populates="tokens")


class Character(Base):
    __tablename__ = "characters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(64))
    profile: Mapped[str] = mapped_column(Text, default="")


class Scene(Base):
    """剧情场次：story_order 决定故事先后，与拍摄日期无关。"""

    __tablename__ = "scenes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)  # S01
    title: Mapped[str] = mapped_column(String(128))
    story_order: Mapped[int] = mapped_column(Integer, unique=True)
    location: Mapped[str] = mapped_column(String(128), default="")
    time_label: Mapped[str] = mapped_column(String(64), default="")  # 夜 / 次日清晨
    synopsis: Mapped[str] = mapped_column(Text, default="")
    script_text: Mapped[str] = mapped_column(Text, default="")  # 虚构剧本本场正文
    reference_image: Mapped[str | None] = mapped_column(String(255), nullable=True)

    states: Mapped[list["StoryState"]] = relationship(
        back_populates="scene", cascade="all, delete-orphan", order_by="StoryState.story_order"
    )
    requirements: Mapped[list["ContinuityRequirement"]] = relationship(
        back_populates="scene", cascade="all, delete-orphan"
    )
    shots: Mapped[list["Shot"]] = relationship(back_populates="scene")


class StoryState(Base):
    """场次内的剧情状态版本，例如 伤前 / 伤后；同一场次两种状态都要能建立和拍摄。"""

    __tablename__ = "story_states"
    __table_args__ = (UniqueConstraint("scene_id", "code", name="uq_state_scene_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scene_id: Mapped[int] = mapped_column(ForeignKey("scenes.id"), index=True)
    code: Mapped[str] = mapped_column(String(32))  # PRE / POST / MAIN
    label: Mapped[str] = mapped_column(String(64))  # 伤前 / 伤后 / 基准
    story_order: Mapped[int] = mapped_column(Integer, default=1)
    description: Mapped[str] = mapped_column(Text, default="")

    scene: Mapped[Scene] = relationship(back_populates="states")


class Asset(Base):
    """可被登记变化、可跨场共用的现场实物/造型载体（道具、服装、角色造型状态）。"""

    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(String(16))  # prop / costume / character
    owner_dept: Mapped[str] = mapped_column(String(32))  # props / wardrobe
    shared: Mapped[bool] = mapped_column(Boolean, default=False)  # 同一道具跨场共用
    description: Mapped[str] = mapped_column(Text, default="")
    reference_image: Mapped[str | None] = mapped_column(String(255), nullable=True)


class ContinuityRequirement(Base):
    """连续性要求：按 场次 × 剧情状态 列出角色/衣装/道具/动作关系。"""

    __tablename__ = "continuity_requirements"
    __table_args__ = (
        UniqueConstraint("scene_id", "state_id", "code", name="uq_req_scene_state_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scene_id: Mapped[int] = mapped_column(ForeignKey("scenes.id"), index=True)
    state_id: Mapped[int] = mapped_column(ForeignKey("story_states.id"), index=True)
    code: Mapped[str] = mapped_column(String(32))  # R01 ...
    category: Mapped[str] = mapped_column(String(16))  # character / costume / prop / action
    title: Mapped[str] = mapped_column(String(200))  # 短标题
    detail: Mapped[str] = mapped_column(Text, default="")  # 完整要求
    owner_dept: Mapped[str] = mapped_column(String(32))  # 负责确认的部门
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    reference_image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    character_id: Mapped[int | None] = mapped_column(ForeignKey("characters.id"), nullable=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"), nullable=True)

    scene: Mapped[Scene] = relationship(back_populates="requirements")
    asset: Mapped[Asset | None] = relationship()
    character: Mapped[Character | None] = relationship()


class ShootDay(Base):
    """拍摄日：日期是现场工作日，独立于剧情故事顺序。"""

    __tablename__ = "shoot_days"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date: Mapped[str] = mapped_column(String(16), index=True)  # YYYY-MM-DD
    label: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), default="active")  # active / closed
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Shot(Base):
    """镜头计划：明确属于某个场次与剧情状态；实际开拍顺序可不按故事顺序。"""

    __tablename__ = "shots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scene_id: Mapped[int] = mapped_column(ForeignKey("scenes.id"), index=True)
    state_id: Mapped[int] = mapped_column(ForeignKey("story_states.id"), index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)  # S03-PRE-01
    seq: Mapped[int] = mapped_column(Integer, default=1)
    shot_size: Mapped[str] = mapped_column(String(32), default="中景")  # 景别
    description: Mapped[str] = mapped_column(Text, default="")
    planned_order: Mapped[int] = mapped_column(Integer, default=0)  # 拍摄日计划顺序（现场调度）
    status: Mapped[str] = mapped_column(String(16), default="planned")  # planned / shot
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    scene: Mapped[Scene] = relationship(back_populates="shots")
    state: Mapped[StoryState] = relationship()
    takes: Mapped[list["Take"]] = relationship(back_populates="shot", cascade="all, delete-orphan")


class Take(Base):
    """条次：每次开机→停机独立一条；重拍新增条次，绝不覆盖失败条次。"""

    __tablename__ = "takes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shot_id: Mapped[int] = mapped_column(ForeignKey("shots.id"), index=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("shoot_days.id"), index=True)
    take_no: Mapped[int] = mapped_column(Integer, default=1)  # 该镜头内第几“条”
    code: Mapped[str] = mapped_column(String(96), unique=True)  # S03-PRE-01-T1
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    started_at: Mapped[datetime] = mapped_column(DateTime)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # recording=已开机未停机；stopped=已停机
    status: Mapped[str] = mapped_column(String(16), default="recording", index=True)

    actual_performance: Mapped[str] = mapped_column(Text, default="")  # 实际表演
    usable_range: Mapped[str] = mapped_column(Text, default="")  # 可用范围
    deviation: Mapped[str] = mapped_column(Text, default="")  # 偏差记录
    verdict: Mapped[str] = mapped_column(String(16), default="recorded")
    # recorded / usable / retake / failed
    review_status: Mapped[str] = mapped_column(String(16), default="normal", index=True)
    # normal / pending_review / cleared / reshoot
    review_note: Mapped[str] = mapped_column(Text, default="")
    exception_snapshot: Mapped[list] = mapped_column(JSON, default=list)  # 开拍时适用的例外快照

    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    shot: Mapped[Shot] = relationship(back_populates="takes")
    notes: Mapped[list["FieldNote"]] = relationship(back_populates="take", cascade="all, delete-orphan")


class Confirmation(Base):
    """部门对“本次拍摄日实际布置”的逐项确认（一条 = 某部门某人对某要求的一次当前表态）。"""

    __tablename__ = "confirmations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("shoot_days.id"), index=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("continuity_requirements.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    result: Mapped[str] = mapped_column(String(16))  # confirmed / mismatch
    note: Mapped[str] = mapped_column(Text, default="")
    image_url: Mapped[str | None] = mapped_column(String(255), nullable=True)  # 现场示意/照片URL（可选）
    evidence_kind: Mapped[str] = mapped_column(String(16), default="on_site")  # on_site=新观察
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)


class SetupChange(Base):
    """部门预先登记的现场变化（也用于补登漏报）。变化传播到绑定同一 Asset 的全部要求。"""

    __tablename__ = "setup_changes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("shoot_days.id"), index=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"), nullable=True, index=True)
    requirement_id: Mapped[int | None] = mapped_column(
        ForeignKey("continuity_requirements.id"), nullable=True, index=True
    )
    registered_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(32), default="adjust")
    # replace / move / adjust / damage / restore / late_report
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    before_desc: Mapped[str] = mapped_column(Text, default="")
    after_desc: Mapped[str] = mapped_column(Text, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime)  # 实物实际变化时间
    registered_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    reported_late: Mapped[bool] = mapped_column(Boolean, default=False)  # 漏报后补登
    found_note: Mapped[str] = mapped_column(Text, default="")  # 发现漏报时的现场说明
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ContinuityException(Base):
    """导演批准的连续性例外：严格限定 镜头 × 要求，带具体理由；不做全场永久免检。"""

    __tablename__ = "continuity_exceptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shot_id: Mapped[int] = mapped_column(ForeignKey("shots.id"), index=True)
    requirement_id: Mapped[int] = mapped_column(
        ForeignKey("continuity_requirements.id"), index=True
    )
    director_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text)  # 具体理由（≥10 字）
    scope_note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="active")  # active / revoked
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoke_reason: Mapped[str] = mapped_column(Text, default="")


class FieldNote(Base):
    """现场说明：场记偏差说明、漏报补说明、复核意见等，追加保留。"""

    __tablename__ = "field_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("shoot_days.id"), index=True)
    take_id: Mapped[int | None] = mapped_column(ForeignKey("takes.id"), nullable=True, index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(32), default="on_site")
    # on_site / late_report / review / system
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    take: Mapped[Take | None] = relationship(back_populates="notes")


class EventLog(Base):
    """操作审计/时间线，供演示报告与活动流使用。"""

    __tablename__ = "event_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day_id: Mapped[int | None] = mapped_column(ForeignKey("shoot_days.id"), nullable=True, index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    detail: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
