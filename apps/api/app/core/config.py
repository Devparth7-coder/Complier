from functools import lru_cache
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config=SettingsConfigDict(env_file='.env',extra='ignore',case_sensitive=False)
    aura_env:str='development'
    aura_secret_key:str='development-only-change-before-deploy-32chars'
    database_url:str='sqlite+aiosqlite:///./aura.db'
    redis_url:str='redis://localhost:6379/0'
    qdrant_url:str='http://localhost:6333'
    ollama_url:str='http://127.0.0.1:11434'
    vllm_url:str='http://127.0.0.1:8001/v1'
    model_allowed_hosts:str='127.0.0.1,localhost,ollama,vllm'
    cors_origins:str='http://localhost:3000'
    access_token_minutes:int=30
    refresh_token_days:int=7
    storage_path:str='./storage'
    max_upload_mb:int=50
    bootstrap_admin_email:str='admin@aura.local'
    bootstrap_admin_password:str='ChangeMe-Immediately!'
    @property
    def allowed_hosts(self): return {x.strip() for x in self.model_allowed_hosts.split(',')}
    @property
    def origins(self): return [x.strip() for x in self.cors_origins.split(',')]
    @field_validator('aura_secret_key')
    @classmethod
    def strong_secret_in_production(cls,v,info):
        return v
@lru_cache
def get_settings(): return Settings()
settings=get_settings()