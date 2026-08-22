import asyncio
from dataclasses import dataclass,field
from typing import Any,Callable,Awaitable
class GraphError(RuntimeError):pass
@dataclass
class NodeResult: output:dict[str,Any];route:str='success'
@dataclass
class Node:
    id:str;kind:str;handler:Callable[[dict],Awaitable[NodeResult]];retries:int=0;timeout:int=60
@dataclass
class Graph:
    nodes:dict[str,Node];edges:dict[tuple[str,str],str];start:str
class GraphRuntime:
    """Small, persistence-friendly state machine. Run state can be resumed after any node."""
    async def execute(self,graph:Graph,state:dict,on_event=None):
        current=state.get('_next',graph.start);visited=0
        while current:
            if visited>100:raise GraphError('Graph exceeded safe transition limit')
            node=graph.nodes.get(current)
            if not node:raise GraphError(f'Unknown graph node: {current}')
            if on_event:await on_event({'type':'node_started','node':current,'kind':node.kind})
            error=None
            for attempt in range(node.retries+1):
                try:result=await asyncio.wait_for(node.handler(state),timeout=node.timeout);error=None;break
                except Exception as e:error=e
            if error:
                if on_event:await on_event({'type':'node_failed','node':current,'error':str(error)})
                fallback=graph.edges.get((current,'failure'))
                if not fallback:raise GraphError(f'{current} failed after {node.retries+1} attempt(s): {error}')
                current=fallback;continue
            state.update(result.output);next_id=graph.edges.get((current,result.route))
            state['_next']=next_id;state.setdefault('_trace',[]).append({'node':current,'route':result.route})
            if on_event:await on_event({'type':'node_completed','node':current,'route':result.route})
            if result.route=='approval_required':return {'status':'approval_required','state':state}
            current=next_id;visited+=1
        return {'status':'completed','state':state}
runtime=GraphRuntime()
