from typing import Any,Literal
from pydantic import BaseModel,Field,HttpUrl,ConfigDict
class LoginRequest(BaseModel):email:str;password:str
class TokenResponse(BaseModel):access_token:str;refresh_token:str;token_type:str='bearer'
class AgentCreate(BaseModel):
    name:str=Field(min_length=3,max_length=120);description:str='';system_prompt:str=Field(min_length=10);model_route:str;tools:list[str]=[];memory_config:dict[str,Any]={};guardrails:dict[str,Any]={}
class AgentOut(AgentCreate):
    model_config=ConfigDict(from_attributes=True);id:str;status:str;version:int
class WorkflowCreate(BaseModel):name:str=Field(min_length=3,max_length=120);description:str='';graph:dict[str,Any]
class RunCreate(BaseModel):workflow_id:str;name:str=Field(min_length=3,max_length=180);objective:str=Field(min_length=5);inputs:dict[str,Any]={}
class ModelEndpointCreate(BaseModel):name:str;provider:Literal['ollama','vllm'];base_url:HttpUrl;capabilities:list[str]=[];config:dict[str,Any]={}
class EvaluationCreate(BaseModel):name:str;target_type:Literal['agent','workflow','model'];target_id:str;dataset:dict[str,Any];metrics:list[str]=['task_success','groundedness','latency']
class ApprovalDecision(BaseModel):decision:Literal['approve','reject'];comment:str=Field(min_length=3,max_length=1000)
