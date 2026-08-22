import time,uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI,Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse,PlainTextResponse
from prometheus_client import Counter,Histogram,generate_latest,CONTENT_TYPE_LATEST
from sqlalchemy import select,text
from app.core.config import settings
from app.db.session import engine,SessionLocal
from app.db.base import Base,User
from app.core.security import hash_password
from app.api.routes import router
REQ=Counter('aura_http_requests_total','HTTP requests',['method','path','status']);LAT=Histogram('aura_http_duration_seconds','Request duration',['path'])
@asynccontextmanager
async def lifespan(app:FastAPI):
    if settings.aura_env=='development':
        async with engine.begin() as conn:await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as db:
        existing=(await db.execute(select(User).where(User.email==settings.bootstrap_admin_email))).scalar_one_or_none()
        if not existing:
            db.add(User(email=settings.bootstrap_admin_email,name='AURA Administrator',password_hash=hash_password(settings.bootstrap_admin_password),role='admin'));await db.commit()
    yield
    await engine.dispose()
app=FastAPI(title='AURA Control Plane API',version='0.1.0',default_response_class=ORJSONResponse,lifespan=lifespan,docs_url='/api/docs',redoc_url=None)
app.add_middleware(CORSMiddleware,allow_origins=settings.origins,allow_credentials=True,allow_methods=['GET','POST','PUT','PATCH','DELETE'],allow_headers=['Authorization','Content-Type','X-Request-ID'])
@app.middleware('http')
async def controls(request:Request,call_next):
    rid=request.headers.get('X-Request-ID') or str(uuid.uuid4());request.state.request_id=rid;started=time.perf_counter()
    response=await call_next(request);response.headers['X-Request-ID']=rid;response.headers['X-Content-Type-Options']='nosniff';response.headers['X-Frame-Options']='DENY';response.headers['Referrer-Policy']='no-referrer';response.headers['Permissions-Policy']='camera=(), microphone=(), geolocation=()';REQ.labels(request.method,request.url.path,response.status_code).inc();LAT.labels(request.url.path).observe(time.perf_counter()-started);return response
@app.get('/health/live',tags=['system'])
async def live():return {'status':'alive','service':'aura-api','version':'0.1.0'}
@app.get('/health/ready',tags=['system'])
async def ready():
    checks={'database':False}
    try:
        async with SessionLocal() as db:await db.execute(text('SELECT 1'));checks['database']=True
    except Exception:pass
    return ORJSONResponse({'status':'ready' if all(checks.values()) else 'not_ready','checks':checks},status_code=200 if all(checks.values()) else 503)
@app.get('/metrics',include_in_schema=False)
async def metrics():return PlainTextResponse(generate_latest().decode(),media_type=CONTENT_TYPE_LATEST)
app.include_router(router,prefix='/api/v1')
