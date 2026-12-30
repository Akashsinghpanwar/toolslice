"""Offline Claude Messages parallel custom client tool continuation."""
from __future__ import annotations

import argparse
import json
import sys

from toolslice import expected_calls_from_turn, ContractError, encode, project_anthropic_payload
from toolslice.tokenizer import count_output_tokens
from .batch_demo import fixture


def assistant_turn():
    # A fixed fixture for the original assistant tool-use blocks, separate
    # from the result list. Real apps extract these from the actual turn.
    return {"role":"assistant","content":[
        {"type":"tool_use","id":"issues-1","name":"list_issues","input":{}},
        {"type":"tool_use","id":"events-1","name":"list_events","input":{}},
    ]}


def offline_send(turn, message):
    import httpx2
    from anthropic import Anthropic
    captured=[]
    def transport(request):
        if request.url.host!="example.invalid" or request.url.path!="/v1/messages":
            raise AssertionError("unexpected fixture destination")
        captured.append(json.loads(request.content))
        return httpx2.Response(200,json={
            "id":"msg_fixture","type":"message","role":"assistant",
            "model":"offline-fixture","content":[{"type":"text","text":"Fixture complete"}],
            "stop_reason":"end_turn","stop_sequence":None,"usage":{"input_tokens":0,"output_tokens":0}})
    tools=[{"name":b["name"],"description":"Read-only fixture",
            "input_schema":{"type":"object","properties":{}}} for b in turn["content"]]
    with httpx2.Client(transport=httpx2.MockTransport(transport),trust_env=False) as http:
        with Anthropic(api_key="offline-fixture-not-a-real-key",base_url="https://example.invalid",
                       http_client=http,max_retries=0) as client:
            client.messages.create(model="offline-fixture",max_tokens=32,tools=tools,messages=[
                {"role":"user","content":"List both fixture record sets."},turn,message])
    if len(captured)!=1:
        raise AssertionError("expected one serialized SDK request")
    return captured[0]


def run_demo(calls,policies,*,max_bytes=None,max_tokens=None):
    turn=assistant_turn()
    expected=expected_calls_from_turn({**turn,"stop_reason":"tool_use"},format="anthropic")
    payload=project_anthropic_payload(calls,policies,expected_calls=expected,max_bytes=max_bytes,
                                     encoding="o200k_base",max_tokens=max_tokens)
    # Refusal stops before SDK construction; never construct raw comparator
    # unless the protected fixture path succeeded.
    after=offline_send(turn,json.loads(payload))
    before=offline_send(turn,{"role":"user","content":[
        {"type":"tool_result","tool_use_id":c["call_id"],"content":encode(c["source"]).decode()}
        for c in calls]})
    a,b=encode(after["messages"][-1]),encode(before["messages"][-1])
    if a!=payload:
        raise RuntimeError("SDK did not preserve projected message")
    return {"before":before,"after":after,"source_bytes":len(b),"output_bytes":len(a),
            "source_tokens":count_output_tokens(b,"o200k_base"),
            "output_tokens":count_output_tokens(a,"o200k_base")}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--max-bytes",type=int)
    p.add_argument("--max-tokens",type=int)
    args=p.parse_args()
    try:
        result=run_demo(*fixture(),max_bytes=args.max_bytes,max_tokens=args.max_tokens)
    except ContractError:
        print("The complete tool-result message was refused.",file=sys.stderr)
        return 1
    print(json.dumps({k:v for k,v in result.items() if k not in ("before","after")},indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
