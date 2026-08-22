from datetime import datetime,timezone
from fastapi import APIRouter,Depends,HTTPException,UploadFile,File,Request,BackgroundTasks
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.db.base import User,Agent,Workflow,Run,ModelEndpoint,DataSource,Evaluation,AuditEvent
from app.schemas.api import *
from app.core.security import verify_password,create_token,current_user,require_roles
from app.services.model_gateway import model_gateway,GatewayError
from app.services.audit import record,verify_chain
from app.tools.document import extract,chunks,DocumentError
router=APIRouter()
@router.post('/auth/token',response_model=TokenResponse)
async def token(form:OAuth2PasswordRequestForm=Depends(),db:AsyncSession=Depends(get_db)):
    user=(await db.execute(select(User).where(User.email==form.username))).scalar_one_or_none()
    if not user or not verify_password(form.password,user.password_hash):raise HTTPException(401,'Invalid credentials')
    return TokenResponse(access_token=create_token(user),refresh_token=create_token(user,'refresh'))
@router.get('/auth/me')
async def me(user:User=Depends(current_user)):return {'id':user.id,'email':user.email,'name':user.name,'role':user.role}
@router.get('/dashboard')
async def dashboard(db:AsyncSession=Depends(get_db),user=Depends(current_user)):
    async def count(model):return (await db.execute(select(func.count()).select_from(model))).scalar()
    return {'agents':await count(Agent),'workflows':await count(Workflow),'runs':await count(Run),'documents':await count(DataSource),'audit_events':await count(AuditEvent),'models_available':(await db.execute(select(func.count()).select_from(ModelEndpoint).where(ModelEndpoint.last_status=='available'))).scalar()}
@router.get('/agents')
async def agents(db:AsyncSession=Depends(get_db),user=Depends(current_user)):return (await db.execute(select(Agent).order_by(Agent.updated_at.desc()))).scalars().all()
@router.post('/agents',response_model=AgentOut,status_code=201)
async def create_agent(data:AgentCreate,request:Request,db:AsyncSession=Depends(get_db),user:User=Depends(require_roles('admin','engineer'))):
    a=Agent(**data.model_dump(),owner_id=user.id);db.add(a);await db.flush();await record(db,'agent.create','agent',actor_id=user.id,resource_id=a.id,detail={'name':a.name},request_id=request.state.request_id);await db.commit();await db.refresh(a);return a
@router.get('/workflows')
async def workflows(db:AsyncSession=Depends(get_db),user=Depends(current_user)):return (await db.execute(select(Workflow).order_by(Workflow.updated_at.desc()))).scalars().all()
@router.post('/workflows',status_code=201)
async def create_workflow(data:WorkflowCreate,request:Request,db:AsyncSession=Depends(get_db),user:User=Depends(require_roles('admin','engineer'))):
    nodes=data.graph.get('nodes',[]);ids={n.get('id') for n in nodes};
    if not nodes or None in ids or len(ids)!=len(nodes):raise HTTPException(422,'Graph nodes require unique IDs')
    w=Workflow(**data.model_dump(),owner_id=user.id);db.add(w);await db.flush();await record(db,'workflow.create','workflow',actor_id=user.id,resource_id=w.id,detail={'nodes':len(nodes)},request_id=request.state.request_id);await db.commit();await db.refresh(w);return w
@router.get('/runs')
async def runs(db:AsyncSession=Depends(get_db),user=Depends(current_user)):return (await db.execute(select(Run).order_by(Run.created_at.desc()).limit(100))).scalars().all()
@router.post('/runs',status_code=202)
async def start_run(data:RunCreate,request:Request,db:AsyncSession=Depends(get_db),user:User=Depends(require_roles('admin','engineer','operator'))):
    w=await db.get(Workflow,data.workflow_id)
    if not w or w.status!='published':raise HTTPException(409,'Workflow must exist and be published')
    model_count=(await db.execute(select(func.count()).select_from(ModelEndpoint).where(ModelEndpoint.enabled==True,ModelEndpoint.last_status=='available'))).scalar()
    if model_count==0:raise HTTPException(409,'No verified local model endpoint is available')
    r=Run(**data.model_dump(exclude={'inputs'}),state={'inputs':data.inputs},started_by=user.id,status='queued');db.add(r);await db.flush();await record(db,'run.create','run',actor_id=user.id,resource_id=r.id,detail={'workflow_id':w.id},request_id=request.state.request_id);await db.commit();await db.refresh(r);return r
@router.post('/runs/{run_id}/approval')
async def approve_run(run_id:str,data:ApprovalDecision,request:Request,db:AsyncSession=Depends(get_db),user:User=Depends(require_roles('admin','approver'))):
    r=await db.get(Run,run_id)
    if not r or r.status!='approval_required':raise HTTPException(409,'Run is not waiting for approval')
    r.status='queued' if data.decision=='approve' else 'rejected';r.state={**r.state,'approval':{'decision':data.decision,'comment':data.comment,'by':user.id,'at':datetime.now(timezone.utc).isoformat()}};await record(db,f'run.{data.decision}','run',actor_id=user.id,resource_id=r.id,detail={'comment':data.comment},request_id=request.state.request_id);await db.commit();return {'id':r.id,'status':r.status}
@router.get('/models/endpoints')
async def endpoints(db:AsyncSession=Depends(get_db),user=Depends(current_user)):return (await db.execute(select(ModelEndpoint))).scalars().all()
@router.post('/models/endpoints',status_code=201)
async def add_endpoint(data:ModelEndpointCreate,request:Request,db:AsyncSession=Depends(get_db),user:User=Depends(require_roles('admin'))):
    try:model_gateway._validate(str(data.base_url))
    except GatewayError as e:raise HTTPException(400,str(e))
    e=ModelEndpoint(**data.model_dump(mode='json'),last_status='not_verified');db.add(e);await db.flush();await record(db,'model_endpoint.create','model_endpoint',actor_id=user.id,resource_id=e.id,request_id=request.state.request_id);await db.commit();await db.refresh(e);return e
@router.post('/models/endpoints/{endpoint_id}/discover')
async def discover(endpoint_id:str,db:AsyncSession=Depends(get_db),user:User=Depends(require_roles('admin','engineer'))):
    e=await db.get(ModelEndpoint,endpoint_id)
    if not e:raise HTTPException(404,'Endpoint not found')
    try:models=await model_gateway.discover(e.provider,e.base_url);e.last_status='available';e.last_checked_at=datetime.now(timezone.utc);await db.commit();return {'endpoint':e.name,'verified':True,'models':[m.__dict__ for m in models]}
    except GatewayError as ex:e.last_status='unreachable';e.last_checked_at=datetime.now(timezone.utc);await db.commit();raise HTTPException(503,str(ex))
@router.post('/data/upload',status_code=201)
async def upload(request:Request,file:UploadFile=File(...),db:AsyncSession=Depends(get_db),user:User=Depends(require_roles('admin','engineer','operator'))):
    data=await file.read(50*1024*1024+1)
    if len(data)>50*1024*1024:raise HTTPException(413,'File exceeds configured limit')
    try:result=extract(file.filename or 'unknown',data)
    except DocumentError as e:raise HTTPException(415,str(e))
    ds=DataSource(name=file.filename or 'upload',kind=result['mime_extension'],status='indexed' if result['text'] else 'vision_required',object_path=f'objects/{result["hash"]}',metadata_json=result['metadata'],acl=[user.role],chunk_count=len(chunks(result['text'])),content_hash=result['hash']);db.add(ds);await db.flush();await record(db,'data.upload','data_source',actor_id=user.id,resource_id=ds.id,detail={'hash':result['hash'],'bytes':len(data)},request_id=request.state.request_id);await db.commit();await db.refresh(ds);return ds
@router.get('/audit')
async def audit(limit:int=100,db:AsyncSession=Depends(get_db),user=Depends(require_roles('admin','auditor'))):return (await db.execute(select(AuditEvent).order_by(AuditEvent.occurred_at.desc()).limit(min(limit,500)))).scalars().all()
@router.get('/audit/verify')
async def verify(db:AsyncSession=Depends(get_db),user=Depends(require_roles('admin','auditor'))):return await verify_chain(db)
