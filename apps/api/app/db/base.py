from datetime import datetime,timezone
from uuid import uuid4
from sqlalchemy import String,DateTime,Boolean,ForeignKey,JSON,Float,Integer,Text
from sqlalchemy.orm import DeclarativeBase,Mapped,mapped_column,relationship

def uid(): return str(uuid4())
def utcnow(): return datetime.now(timezone.utc)
class Base(DeclarativeBase): pass
class TimestampMixin:
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow,index=True)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow,onupdate=utcnow)
class User(Base,TimestampMixin):
    __tablename__='users';id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid);email:Mapped[str]=mapped_column(String(255),unique=True,index=True);name:Mapped[str]=mapped_column(String(120));password_hash:Mapped[str]=mapped_column(String(255));role:Mapped[str]=mapped_column(String(30),default='viewer');is_active:Mapped[bool]=mapped_column(Boolean,default=True)
class Agent(Base,TimestampMixin):
    __tablename__='agents';id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid);name:Mapped[str]=mapped_column(String(120),index=True);description:Mapped[str]=mapped_column(Text,default='');system_prompt:Mapped[str]=mapped_column(Text);model_route:Mapped[str]=mapped_column(String(80));tools:Mapped[list]=mapped_column(JSON,default=list);memory_config:Mapped[dict]=mapped_column(JSON,default=dict);guardrails:Mapped[dict]=mapped_column(JSON,default=dict);status:Mapped[str]=mapped_column(String(20),default='draft');version:Mapped[int]=mapped_column(Integer,default=1);owner_id:Mapped[str]=mapped_column(ForeignKey('users.id'))
class Workflow(Base,TimestampMixin):
    __tablename__='workflows';id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid);name:Mapped[str]=mapped_column(String(120));description:Mapped[str]=mapped_column(Text,default='');graph:Mapped[dict]=mapped_column(JSON);status:Mapped[str]=mapped_column(String(20),default='draft');version:Mapped[int]=mapped_column(Integer,default=1);owner_id:Mapped[str]=mapped_column(ForeignKey('users.id'))
class Run(Base,TimestampMixin):
    __tablename__='runs';id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid);workflow_id:Mapped[str]=mapped_column(ForeignKey('workflows.id'));name:Mapped[str]=mapped_column(String(180));objective:Mapped[str]=mapped_column(Text);status:Mapped[str]=mapped_column(String(30),default='queued',index=True);state:Mapped[dict]=mapped_column(JSON,default=dict);current_node:Mapped[str|None]=mapped_column(String(100),nullable=True);progress:Mapped[int]=mapped_column(Integer,default=0);error:Mapped[str|None]=mapped_column(Text,nullable=True);started_by:Mapped[str]=mapped_column(ForeignKey('users.id'));completed_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
class ModelEndpoint(Base,TimestampMixin):
    __tablename__='model_endpoints';id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid);name:Mapped[str]=mapped_column(String(100));provider:Mapped[str]=mapped_column(String(30));base_url:Mapped[str]=mapped_column(String(500));enabled:Mapped[bool]=mapped_column(Boolean,default=True);capabilities:Mapped[list]=mapped_column(JSON,default=list);last_status:Mapped[str]=mapped_column(String(30),default='not_verified');last_checked_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True);config:Mapped[dict]=mapped_column(JSON,default=dict)
class DataSource(Base,TimestampMixin):
    __tablename__='data_sources';id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid);name:Mapped[str]=mapped_column(String(255));kind:Mapped[str]=mapped_column(String(40));status:Mapped[str]=mapped_column(String(30),default='processing');object_path:Mapped[str]=mapped_column(String(500));metadata_json:Mapped[dict]=mapped_column(JSON,default=dict);acl:Mapped[list]=mapped_column(JSON,default=list);chunk_count:Mapped[int]=mapped_column(Integer,default=0);content_hash:Mapped[str]=mapped_column(String(64))
class Evaluation(Base,TimestampMixin):
    __tablename__='evaluations';id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid);name:Mapped[str]=mapped_column(String(150));target_type:Mapped[str]=mapped_column(String(40));target_id:Mapped[str]=mapped_column(String(36));status:Mapped[str]=mapped_column(String(30),default='queued');metrics:Mapped[dict]=mapped_column(JSON,default=dict);dataset:Mapped[dict]=mapped_column(JSON,default=dict);score:Mapped[float|None]=mapped_column(Float,nullable=True)
class AuditEvent(Base):
    __tablename__='audit_events';id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid);occurred_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow,index=True);actor_id:Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);action:Mapped[str]=mapped_column(String(120),index=True);resource_type:Mapped[str]=mapped_column(String(80));resource_id:Mapped[str|None]=mapped_column(String(36),nullable=True);result:Mapped[str]=mapped_column(String(30));detail:Mapped[dict]=mapped_column(JSON,default=dict);request_id:Mapped[str|None]=mapped_column(String(36));source_ip:Mapped[str|None]=mapped_column(String(80));previous_hash:Mapped[str]=mapped_column(String(64));event_hash:Mapped[str]=mapped_column(String(64),unique=True)
