from datetime import datetime,timedelta,timezone
from jose import jwt,JWTError
from pwdlib import PasswordHash
from fastapi import Depends,HTTPException,status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.db.session import get_db
from app.db.base import User
ph=PasswordHash.recommended();oauth=OAuth2PasswordBearer(tokenUrl='/api/v1/auth/token')
def hash_password(v:str)->str:return ph.hash(v)
def verify_password(raw:str,hashed:str)->bool:return ph.verify(raw,hashed)
def create_token(user:User,kind='access'):
    expires=datetime.now(timezone.utc)+(timedelta(minutes=settings.access_token_minutes) if kind=='access' else timedelta(days=settings.refresh_token_days))
    return jwt.encode({'sub':user.id,'role':user.role,'type':kind,'exp':expires},settings.aura_secret_key,algorithm='HS256')
async def current_user(token:str=Depends(oauth),db:AsyncSession=Depends(get_db)):
    try:
        p=jwt.decode(token,settings.aura_secret_key,algorithms=['HS256']);uid=p.get('sub')
        if not uid or p.get('type')!='access':raise ValueError()
    except (JWTError,ValueError):raise HTTPException(status_code=401,detail='Invalid or expired credentials',headers={'WWW-Authenticate':'Bearer'})
    user=(await db.execute(select(User).where(User.id==uid,User.is_active==True))).scalar_one_or_none()
    if not user:raise HTTPException(status_code=401,detail='Account unavailable')
    return user
def require_roles(*roles):
    async def guard(user:User=Depends(current_user)):
        if user.role not in roles:raise HTTPException(status_code=403,detail='Insufficient role for this operation')
        return user
    return guard
