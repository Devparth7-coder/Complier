import pytest
from app.runtime.graph import Graph,Node,NodeResult,GraphRuntime
@pytest.mark.asyncio
async def test_graph_routes_and_persists_trace():
    async def first(s):return NodeResult({'value':2})
    async def second(s):return NodeResult({'value':s['value']*3})
    g=Graph({'a':Node('a','tool',first),'b':Node('b','agent',second)},{('a','success'):'b',('b','success'):None},'a')
    result=await GraphRuntime().execute(g,{})
    assert result['status']=='completed';assert result['state']['value']==6;assert len(result['state']['_trace'])==2
@pytest.mark.asyncio
async def test_graph_stops_for_human_approval():
    async def gate(s):return NodeResult({},'approval_required')
    g=Graph({'gate':Node('gate','approval',gate)},{},'gate')
    result=await GraphRuntime().execute(g,{})
    assert result['status']=='approval_required'
