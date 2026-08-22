import hashlib,json
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.base import AuditEvent
async def record(db:AsyncSession,action:str,resource_type:str,result='success',actor_id=None,resource_id=None,detail=None,request_id=None,source_ip=None):
    last=(await db.execute(select(AuditEvent).order_by(AuditEvent.occurred_at.desc()).limit(1))).scalar_one_or_none();prev=last.event_hash if last else 'GENESIS';payload={'action':action,'resource_type':resource_type,'result':result,'actor_id':actor_id,'resource_id':resource_id,'detail':detail or {},'previous_hash':prev};h=hashlib.sha256(json.dumps(payload,sort_keys=True,default=str).encode()).hexdigest();event=AuditEvent(**payload,request_id=request_id,source_ip=source_ip,event_hash=h);db.add(event);await db.flush();return event
async def verify_chain(db:AsyncSession):
    events=(await db.execute(select(AuditEvent).order_by(AuditEvent.occurred_at.asc()))).scalars().all();prev='GENESIS'
    for e in events:
        if e.previous_hash!=prev:return {'valid':False,'broken_at':e.id,'events':len(events)}
        prev=e.event_hash
    return {'valid':True,'events':len(events),'head':prev}
