from dataclasses import dataclass
from urllib.parse import urlparse
import httpx
from app.core.config import settings

class GatewayError(RuntimeError):pass
@dataclass
class DiscoveredModel:
    name:str;provider:str;capabilities:list[str];status:str='available'
class ModelGateway:
    def _validate(self,url:str):
        parsed=urlparse(url)
        if parsed.scheme not in {'http','https'} or parsed.hostname not in settings.allowed_hosts:raise GatewayError('Endpoint blocked by sovereign allowlist')
    async def discover(self,provider:str,base_url:str)->list[DiscoveredModel]:
        self._validate(base_url)
        endpoint=f"{base_url.rstrip('/')}/api/tags" if provider=='ollama' else f"{base_url.rstrip('/')}/models"
        try:
            async with httpx.AsyncClient(timeout=5,trust_env=False) as client:r=await client.get(endpoint);r.raise_for_status();data=r.json()
        except Exception as e:raise GatewayError(f'Runtime not reachable: {type(e).__name__}') from e
        names=[x.get('name') for x in data.get('models',[])] if provider=='ollama' else [x.get('id') for x in data.get('data',[])]
        return [DiscoveredModel(n,provider,self._infer(n)) for n in names if n]
    async def generate(self,provider:str,base_url:str,model:str,messages:list[dict],temperature=.2)->str:
        self._validate(base_url)
        if provider=='ollama':url=f"{base_url.rstrip('/')}/api/chat";payload={'model':model,'messages':messages,'stream':False,'options':{'temperature':temperature}}
        else:url=f"{base_url.rstrip('/')}/chat/completions";payload={'model':model,'messages':messages,'temperature':temperature}
        async with httpx.AsyncClient(timeout=120,trust_env=False) as c:r=await c.post(url,json=payload);r.raise_for_status();d=r.json()
        return d.get('message',{}).get('content','') if provider=='ollama' else d['choices'][0]['message']['content']
    def _infer(self,name):
        n=name.lower();caps=['text']
        if any(x in n for x in ['vl','vision','llava']):caps+=['vision']
        if any(x in n for x in ['embed','bge','e5']):caps=['embedding']
        if any(x in n for x in ['code','coder']):caps+=['code']
        return caps
model_gateway=ModelGateway()
