"""Read one JSON document and emit only its contracted projection."""
import argparse
import json
from pathlib import Path
import sys
from .core import (BudgetExceeded, ContractError, encode, project, project_payload,
                   _validate_budget_options, _enforce_tokens)
from .raw import DEFAULT_MAX_INPUT_BYTES, _decode_json
from .schema import output_schema, policy_from_schema
from .compatibility import compare_policies
from .demo import demo
from .scope import expected_calls_from_turn
from .mcp import project_mcp_payload, project_mcp_batch_payload
from .batch import (project_batch_payload, project_responses_payload,
                    project_bedrock_payload, project_anthropic_payload,
                    project_chat_completions_payload)

_BATCH_FORMATS = {
    "generic": project_batch_payload,
    "responses": project_responses_payload,
    "bedrock": project_bedrock_payload,
    "anthropic": project_anthropic_payload,
    "chat-completions": project_chat_completions_payload,
}


def _load(path, max_input_bytes=DEFAULT_MAX_INPUT_BYTES):
    # Explicit cap, no hidden reads or remote input.
    with (sys.stdin.buffer if path == "-" else Path(path).open("rb")) as stream:
        raw = stream.read(max_input_bytes + 1)
    return _decode_json(raw, max_input_bytes)


def _emit_report(report):
    # Match stdout's UTF-8 wire encoding for machine-readable diagnostics,
    # regardless of the host's text-stream code page.
    sys.stderr.buffer.write(json.dumps(report).encode("utf-8") + b"\n")


def _batch_report(payload, format, calls, *, max_bytes, encoding, max_tokens):
    # Only measure the emitted envelope. The input result-file envelope is
    # not a comparable model message, so don't claim source savings here.
    report = {"format": format, "calls": calls, "output_bytes": len(payload)}
    if max_bytes is not None:
        report.update(max_bytes=max_bytes, remaining_bytes=max_bytes - len(payload))
    if encoding is not None:
        from .tokenizer import count_output_tokens
        tokens = count_output_tokens(payload, encoding)
        _enforce_tokens(tokens, max_tokens)
        report.update(encoding=encoding, output_tokens=tokens)
        if max_tokens is not None:
            report.update(max_tokens=max_tokens, remaining_tokens=max_tokens - tokens)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="toolslice")
    parser.add_argument("source", nargs="?", help="JSON source (or -); policy file in --schema mode; output schema in --policy-from-schema mode; old policy in --compare mode")
    parser.add_argument("policy", nargs="?", help="JSON field contract; new policy in --compare mode")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="run the bundled offline synthetic walkthrough")
    mode.add_argument("--schema", action="store_true", help="emit the policy's derived output JSON Schema")
    mode.add_argument("--policy-from-schema", action="store_true", help="import a supported closed output JSON Schema")
    mode.add_argument("--compare", action="store_true", help="compare old/new projected-output contracts")
    mode.add_argument("--batch-format", choices=tuple(_BATCH_FORMATS),
                      help="project a complete batch into the selected JSON envelope")
    mode.add_argument("--mcp-source", choices=("structured", "text"),
                      help="project selected JSON representation of a decoded MCP result")
    mode.add_argument("--scope-from", choices=("responses", "bedrock", "anthropic", "chat-completions"),
                      help="extract originating client call IDs/names from a completed assistant turn")
    parser.add_argument("--allow-tool-errors", action="store_true",
                        help="allow explicit failed=true records for Claude or supported Bedrock models")
    parser.add_argument("--expected-calls", help="independent original call ID/name JSON file; required for batch mode")
    parser.add_argument("--mcp-batch-sources", help="trusted per-tool structured/text JSON map; requires --batch-format")
    parser.add_argument("--max-input-bytes", type=int,
                        help="per JSON input file/stdin byte cap (1 to 10,000,000; default 10,000,000)")
    parser.add_argument("--max-bytes", type=int)
    parser.add_argument("--encoding", help="optional tiktoken encoding name")
    parser.add_argument("--max-tokens", type=int, help="hard literal JSON token budget; requires --encoding")
    parser.add_argument("--report", action="store_true", help="write size report to stderr (batch: complete output envelope only)")
    args = parser.parse_args(argv)
    if args.demo:
        if args.source is not None or args.policy is not None or args.report or args.max_input_bytes is not None:
            parser.error("--demo takes no source or policy files, --report or --max-input-bytes")
    elif args.source is None:
        parser.error("a source or policy file is required")
    if (args.schema or args.policy_from_schema or args.scope_from) and (args.policy is not None or args.max_bytes is not None or args.report or args.encoding is not None or args.max_tokens is not None):
        parser.error("schema conversion or scope extraction takes one input file and no projection options")
    if args.compare and (args.max_bytes is not None or args.report or args.encoding is not None or args.max_tokens is not None):
        parser.error("--compare takes two policies and no projection options")
    if not args.schema and not args.policy_from_schema and not args.scope_from and not args.demo and args.policy is None:
        parser.error("a policy file is required")
    if args.mcp_source and args.report:
        parser.error("--mcp-source does not support --report")
    if args.mcp_batch_sources is not None and not args.batch_format:
        parser.error("--mcp-batch-sources requires --batch-format")
    if args.mcp_batch_sources is not None and args.allow_tool_errors:
        parser.error("MCP batch projection does not convert tool errors into output")
    if args.allow_tool_errors and args.batch_format not in ("anthropic", "bedrock"):
        parser.error("--allow-tool-errors requires anthropic or bedrock batch format")
    if args.batch_format:
        if args.expected_calls is None:
            parser.error("batch mode requires --expected-calls")
    elif args.expected_calls is not None:
        parser.error("--expected-calls requires --batch-format")
    if (args.source, args.policy, args.expected_calls, args.mcp_batch_sources).count("-") > 1:
        parser.error("only one input can use stdin")
    if args.max_input_bytes is not None and not 1 <= args.max_input_bytes <= DEFAULT_MAX_INPUT_BYTES:
        parser.error("--max-input-bytes must be between 1 and 10000000")
    input_limit = DEFAULT_MAX_INPUT_BYTES if args.max_input_bytes is None else args.max_input_bytes

    def load(path):
        return _load(path, input_limit)

    try:
        if args.demo:
            print(demo(max_bytes=args.max_bytes, encoding=args.encoding, max_tokens=args.max_tokens))
            return 0
        if args.schema:
            sys.stdout.buffer.write(encode(output_schema(load(args.source))) + b"\n")
            return 0
        if args.policy_from_schema:
            sys.stdout.buffer.write(encode(policy_from_schema(load(args.source))) + b"\n")
            return 0
        if args.scope_from:
            scope = expected_calls_from_turn(load(args.source), format=args.scope_from)
            sys.stdout.buffer.write(encode(scope) + b"\n")
            return 0
        if args.compare:
            report = compare_policies(load(args.source), load(args.policy))
            sys.stdout.buffer.write(encode(report) + b"\n")
            return 0 if report["old_accepts_new_outputs"] else 1
        source, policy = load(args.source), load(args.policy)
        options = {"max_bytes": args.max_bytes, "encoding": args.encoding,
                   "max_tokens": args.max_tokens}
        if args.batch_format:
            expected = load(args.expected_calls)
            # Do not let a JSON null disable the optional SDK coverage check.
            if type(expected) is not list or not expected:
                raise ContractError("expected calls must be a nonempty JSON array")
            if args.report:
                # Validate the original options before projection. The adapter
                # enforces bytes; report mode counts/enforces tokens once on
                # the exact returned envelope, before any stdout is written.
                _validate_budget_options(**options)
                options.update(encoding=None, max_tokens=None)
            if args.mcp_batch_sources is not None:
                payload = project_mcp_batch_payload(
                    source, policy, sources=load(args.mcp_batch_sources),
                    expected_calls=expected, format=args.batch_format, **options)
            else:
                if args.allow_tool_errors:
                    options["allow_tool_errors"] = True
                payload = _BATCH_FORMATS[args.batch_format](
                    source, policy, expected_calls=expected, **options)
            if args.report:
                report = _batch_report(payload, args.batch_format, len(expected),
                                       max_bytes=args.max_bytes, encoding=args.encoding,
                                       max_tokens=args.max_tokens)
                sys.stdout.buffer.write(payload + b"\n")
                _emit_report(report)
            else:
                sys.stdout.buffer.write(payload + b"\n")
        elif args.mcp_source:
            sys.stdout.buffer.write(project_mcp_payload(source, policy, source=args.mcp_source, **options) + b"\n")
        elif args.report:
            result = project(source, policy, **options)
            sys.stdout.buffer.write(encode(result.value) + b"\n")
            _emit_report(result.report())
        else:
            sys.stdout.buffer.write(project_payload(source, policy, **options) + b"\n")
        return 0
    except BudgetExceeded as exc:
        print(f"toolslice: {exc}", file=sys.stderr)
        return 1
    except (ContractError, ValueError, OSError, RecursionError) as exc:
        # Do not echo raw JSON, file contents, or parse excerpts.
        if isinstance(exc, ContractError):
            print(f"toolslice: {exc}", file=sys.stderr)
        else:
            print("toolslice: could not read valid JSON input", file=sys.stderr)
        return 2
