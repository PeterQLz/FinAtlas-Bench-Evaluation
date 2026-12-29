#!/usr/bin/env python3
"""Generate macro anchors using an OpenAI-compatible API.

Shared data, checkpoint, prompt and generation helpers are also imported by
evalutaion.py for its local Qwen3.5-4B judge.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import re
import sys
import time
import urllib.request
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent
DATA_COMMIT = "bc00a1d0ba7ee2c9526a0edd576ce887162f6958"
DATA_SHA256 = "6e7781a8098c9e1a6e670cb9f917753d391ada73131e2369a678b8f19f998928"
DATA_URL = f"https://raw.githubusercontent.com/PeterQLz/FinAtlas/{DATA_COMMIT}/FinAtlas_Bench.parquet"
DEFAULT_MODEL = "Qwen/Qwen3.5-4B"
DEFAULT_API_MODEL = "MiniMax-M3.1-Flash"
DEFAULT_API_URL = "https://api.minimax.io/v1"
PROTOCOL = "macro-original-reference-v0.1"


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def fingerprint(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False).encode("utf-8")).hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                   encoding="utf-8")
    os.replace(tmp, path)


def strict_json(text: str):
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError(f"Duplicate JSON key: {k}")
            result[k] = v
        return result
    def invalid_constant(value):
        raise ValueError(f"Invalid JSON constant: {value}")
    return json.loads(text, object_pairs_hook=pairs, parse_constant=invalid_constant)


def parse_events(answer: str) -> list[str]:
    value = strict_json(answer.strip())
    if not isinstance(value, dict) or set(value) != {"events"}:
        raise ValueError('Expected exactly {"events": [...]}')
    events = value["events"]
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    if any(not isinstance(s, str) or not s.strip() for s in events):
        raise ValueError("Every event must be a nonempty string")
    return [s.strip() for s in events]


def read_prompt(path: Path) -> tuple[str, str]:
    text = path.read_text(encoding="utf-8")
    fields = []
    for heading in ("System", "User"):
        match = re.search(rf"^## {heading}\s*\n+\x60\x60\x60text\r?\n(.*?)\x60\x60\x60",
                          text, re.M | re.S)
        if not match:
            raise ValueError(f"Missing ## {heading} text block in {path}")
        fields.append(match.group(1).strip())
    return fields[0], fields[1]


def render(template: str, **values) -> str:
    # Replace only known placeholders, not the literal JSON braces in prompts.
    pattern = "|".join(re.escape("{" + k + "}") for k in values)
    return re.sub(pattern, lambda m: str(values[m.group(0)[1:-1]]), template)


def get_data(path: str | None, offline: bool = False) -> Path:
    if path:
        resolved = Path(path).expanduser().resolve()
        if not resolved.is_file():
            raise FileNotFoundError(resolved)
        return resolved
    resolved = ROOT / ".cache" / f"FinAtlas_Bench-{DATA_COMMIT}.parquet"
    if not resolved.exists():
        if offline:
            raise FileNotFoundError("Dataset is not cached. Supply --data /path/to/file.parquet.")
        resolved.parent.mkdir(parents=True, exist_ok=True)
        tmp = resolved.with_suffix(".download")
        req = urllib.request.Request(DATA_URL, headers={"User-Agent": "FinAtlas-Bench-Evaluation"})
        print("Downloading the pinned public benchmark...", flush=True)
        with urllib.request.urlopen(req, timeout=120) as src, tmp.open("wb") as dst:
            while block := src.read(1024 * 1024):
                dst.write(block)
        if digest(tmp) != DATA_SHA256:
            tmp.unlink()
            raise ValueError("Downloaded dataset checksum does not match the pinned benchmark")
        os.replace(tmp, resolved)
    if digest(resolved) != DATA_SHA256:
        raise ValueError("Cached benchmark checksum mismatch. Use a verified file with --data.")
    return resolved


def load_rows(path: Path, references: bool = False) -> tuple[list[dict], str]:
    import pyarrow.parquet as pq
    file_hash = digest(path)
    parquet = pq.ParquetFile(path)
    required = {"Text", "Timestamp"}
    if references:
        required.add("Macro_Event")
    missing = required - set(parquet.schema_arrow.names)
    if missing:
        raise ValueError(f"Missing Parquet columns: {sorted(missing)}")
    columns = sorted(required | ({"Type"} & set(parquet.schema_arrow.names)))
    rows = []
    for i, raw in enumerate(parquet.read(columns=columns).to_pylist()):
        text, timestamp = raw["Text"], raw["Timestamp"]
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Empty or invalid Text at row {i}")
        timestamp = str(timestamp) if timestamp is not None else ""
        row = {"id": f"{file_hash[:16]}:{i}", "row": i, "text": text,
               "timestamp": timestamp, "source": str(raw.get("Type", "UNKNOWN")),
               "input_hash": fingerprint({"text": text, "timestamp": timestamp})}
        if references:
            value = raw["Macro_Event"]
            value = strict_json(value) if isinstance(value, str) else value
            if not isinstance(value, list):
                raise ValueError(f"Macro_Event must be an array at row {i}")
            anchors = []
            for event in value:
                anchor = event.get("anchor") if isinstance(event, dict) else event
                if not isinstance(anchor, str) or not anchor.strip():
                    raise ValueError(f"Invalid reference anchor at row {i}")
                anchors.append(anchor.strip())
            row["references"] = anchors
        rows.append(row)
    if not rows:
        raise ValueError("Dataset is empty")
    return rows, file_hash


def load_jsonl(path: Path, repair_tail: bool = False) -> dict[str, dict]:
    if not path.exists():
        return {}
    raw = path.read_bytes()
    lines = raw.splitlines(keepends=True)
    result = {}
    offset = 0
    for i, line in enumerate(lines):
        try:
            value = strict_json(line.decode("utf-8"))
            if not isinstance(value, dict) or not isinstance(value.get("id"), str):
                raise ValueError("Each JSONL record must have a string id")
        except (ValueError, UnicodeError) as exc:
            if repair_tail and i == len(lines) - 1 and not line.endswith(b"\n"):
                backup = path.with_name(path.name + f".interrupted-tail-{time.time_ns()}")
                backup.write_bytes(line)
                with path.open("r+b") as f:
                    f.truncate(offset)
                print(f"Saved interrupted tail to {backup}", flush=True)
                break
            raise ValueError(f"Invalid JSONL at {path}, line {i + 1}: {exc}") from exc
        if value["id"] in result:
            raise ValueError(f"Duplicate ID in {path}: {value['id']}")
        result[value["id"]] = value
        offset += len(line)
    if lines and offset == len(raw) and not raw.endswith(b"\n"):
        with path.open("ab") as f:
            f.write(b"\n")
    return result


def append_jsonl(path: Path, value) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def start_run(directory: Path, config: dict, resume: bool) -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    manifest_path = directory / "run.json"
    signature = fingerprint(config)
    if manifest_path.exists():
        if not resume:
            raise ValueError(f"{directory} already has a run. Use --resume or a new --output-dir.")
        old = strict_json(manifest_path.read_text(encoding="utf-8"))
        if old["signature"] != signature:
            raise ValueError("Run configuration changed. Use a new --output-dir.")
        return old
    if any(directory.iterdir()):
        raise ValueError(f"Refusing to mix a new run with existing files in {directory}")
    manifest = {"signature": signature, "config": config, "created_unix": time.time()}
    atomic_json(manifest_path, manifest)
    return manifest


def package_versions() -> dict:
    result = {}
    for name in ("torch", "transformers", "accelerate", "huggingface-hub", "pyarrow", "openai"):
        try:
            result[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            result[name] = None
    return result


def add_model_args(parser, model_flag="--model", output_tokens=1024):
    parser.add_argument(model_flag, dest="model", default=DEFAULT_MODEL,
                        help="Hugging Face model ID or local model directory")
    parser.add_argument("--revision", default="main", help="Model commit/tag; resolved commit is recorded")
    parser.add_argument("--device", default="auto", help="auto, cpu, cuda, cuda:0, or mps")
    parser.add_argument("--dtype", choices=["auto", "bfloat16", "float16", "float32"], default="auto")
    parser.add_argument("--model-class", choices=["auto", "causal", "image-text"], default="auto")
    parser.add_argument("--prompt-format", choices=["auto", "chat", "plain"], default="auto")
    parser.add_argument("--attention", choices=["sdpa", "eager"], default="sdpa")
    parser.add_argument("--thinking", choices=["off", "on"], default="off",
                        help="Controls enable_thinking for templates that support it")
    parser.add_argument("--max-input-tokens", type=int, default=32768,
                        help="Reject longer inputs, never silently truncate")
    parser.add_argument("--max-new-tokens", type=int, default=output_tokens)
    parser.add_argument("--temperature", type=float, default=0.0,
                        help="0 uses greedy decoding; a positive value enables sampling")
    parser.add_argument("--top-p", type=float, default=1.0)
    parser.add_argument("--top-k", type=int, default=0)
    parser.add_argument("--repetition-penalty", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--offline", action="store_true", help="Use cached/local models and data only")
    parser.add_argument("--trust-remote-code", action="store_true",
                        help="Opt in only for models requiring custom implementation")


def validate_model_args(args):
    if args.max_input_tokens < 1 or args.max_new_tokens < 1:
        raise ValueError("Token limits must be positive")
    if (not math.isfinite(args.temperature) or not math.isfinite(args.top_p)
            or args.temperature < 0 or not 0 < args.top_p <= 1 or args.top_k < 0):
        raise ValueError("Invalid sampling parameters")
    if not math.isfinite(args.repetition_penalty) or args.repetition_penalty <= 0:
        raise ValueError("repetition-penalty must be positive")


def model_settings(args) -> dict:
    keys = ("model", "revision", "device", "dtype", "model_class", "prompt_format",
            "attention", "thinking", "max_input_tokens", "max_new_tokens",
            "temperature", "top_p", "top_k", "repetition_penalty", "seed",
            "trust_remote_code")
    return {k: getattr(args, k) for k in keys}


def resolve_model(args) -> dict:
    path = Path(args.model).expanduser()
    if path.is_dir():
        path = path.resolve()
        files = sorted(p for p in path.rglob("*") if p.is_file() and
                       p.suffix in {".json", ".safetensors", ".bin", ".model", ".jinja",
                                    ".tiktoken", ".txt", ".py"})
        if not (path / "config.json").exists():
            raise ValueError(f"Local model directory has no config.json: {path}")
        print("Hashing local model files for reproducibility...", flush=True)
        return {"path": str(path), "kind": "local",
                "content_hash": fingerprint({str(p.relative_to(path)): digest(p) for p in files})}
    from huggingface_hub import snapshot_download
    path = Path(snapshot_download(
        args.model, revision=args.revision, local_files_only=args.offline,
        allow_patterns=["*.json", "*.safetensors", "*.bin", "*.model", "*.txt",
                        "*.tiktoken", "*.jinja", "*.py"],
    )).resolve()
    return {"path": str(path), "kind": "huggingface", "repository": args.model,
            "resolved_revision": path.name}


class LocalGenerator:
    """One model, one document at a time; keeps peak memory predictable."""

    def __init__(self, args, spec: dict):
        import torch
        import transformers
        from transformers import (AutoConfig, AutoModelForCausalLM,
                                  AutoModelForImageTextToText, AutoTokenizer)
        self.torch, self.args = torch, args
        transformers.set_seed(args.seed)
        device = args.device
        if device == "auto":
            device = "cuda:0" if torch.cuda.is_available() else (
                "mps" if torch.backends.mps.is_available() else "cpu")
        if device == "cuda":
            device = "cuda:0"
        self.device = torch.device(device)
        if self.device.type == "cuda":
            if not torch.cuda.is_available():
                raise ValueError("CUDA is unavailable. Use --device cpu or install a CUDA PyTorch build.")
            torch.cuda.set_device(self.device)
        dtype_name = args.dtype
        if dtype_name == "auto":
            dtype_name = ("bfloat16" if torch.cuda.is_bf16_supported() else "float16") if (
                self.device.type == "cuda") else "float32"
        self.dtype_name = dtype_name
        kwargs = dict(local_files_only=True, trust_remote_code=args.trust_remote_code)
        config = AutoConfig.from_pretrained(spec["path"], **kwargs)
        selected = args.model_class
        if selected == "auto":
            selected = "image-text" if type(config) in AutoModelForImageTextToText._model_mapping else "causal"
        if selected == "image-text":
            model_class = AutoModelForImageTextToText
        else:
            model_class = AutoModelForCausalLM
        # The benchmark is text-only, even when the checkpoint includes vision.
        # Load its official tokenizer/template without image or video processing.
        self.interface = self.tokenizer = AutoTokenizer.from_pretrained(spec["path"], **kwargs)
        template = getattr(self.interface, "chat_template", None) or getattr(self.tokenizer, "chat_template", None)
        self.use_chat = args.prompt_format != "plain" and bool(template)
        if args.prompt_format == "chat" and not template:
            raise ValueError("This model has no chat template. Select --prompt-format plain.")
        self.model = model_class.from_pretrained(
            spec["path"], config=config, dtype=getattr(torch, dtype_name),
            device_map={"": str(self.device)}, attn_implementation=args.attention, **kwargs)
        self.model.eval()
        self.model.requires_grad_(False)
        text_config = config.get_text_config() if hasattr(config, "get_text_config") else config
        self.context_limit = getattr(text_config, "max_position_embeddings", None)
        self.runtime = {"model_class": type(self.model).__name__, "device": str(self.device),
                        "dtype": dtype_name, "prompt_format": "chat" if self.use_chat else "plain"}
        print(json.dumps(self.runtime), flush=True)

    def encode(self, system: str, user: str):
        if self.use_chat:
            messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
            try:
                encoded = self.interface.apply_chat_template(
                    messages, add_generation_prompt=True, tokenize=True,
                    return_dict=True, return_tensors="pt",
                    enable_thinking=self.args.thinking == "on")
            except Exception as exc:
                raise ValueError("Chat template could not encode this request. Check the model's template, "
                                 "or explicitly select --prompt-format plain.") from exc
        else:
            encoded = self.tokenizer(system + "\n\n" + user + "\n\nAnswer:\n",
                                     return_tensors="pt", add_special_tokens=True)
        n = encoded["input_ids"].shape[-1]
        if n > self.args.max_input_tokens:
            raise ValueError(f"Input has {n} tokens, above --max-input-tokens={self.args.max_input_tokens}. "
                             "No text was truncated. Increase the limit in a new output directory.")
        if self.context_limit and n + self.args.max_new_tokens > self.context_limit:
            raise ValueError(f"Input plus generation budget exceeds model context {self.context_limit}")
        return encoded

    def generate(self, system: str, user: str, sample_seed: int) -> dict:
        args, torch = self.args, self.torch
        import transformers
        transformers.set_seed(sample_seed)
        encoded = self.encode(system, user)
        encoded = {k: v.to(self.device) if hasattr(v, "to") else v for k, v in encoded.items()}
        n = encoded["input_ids"].shape[-1]
        from transformers import GenerationConfig
        base = self.model.generation_config
        eos = base.eos_token_id
        if eos is None:
            eos = self.tokenizer.eos_token_id
        pad = self.tokenizer.pad_token_id
        if pad is None:
            pad = eos[0] if isinstance(eos, list) else eos
        generation = GenerationConfig(
            do_sample=args.temperature > 0, num_beams=1, max_new_tokens=args.max_new_tokens,
            repetition_penalty=args.repetition_penalty, eos_token_id=eos, pad_token_id=pad,
            use_cache=True,
        )
        if args.temperature > 0:
            generation.temperature, generation.top_p, generation.top_k = args.temperature, args.top_p, args.top_k
        started = time.perf_counter()
        with torch.inference_mode():
            output = self.model.generate(**encoded, generation_config=generation)
        tokens = output[0, n:]
        answer = self.tokenizer.decode(tokens, skip_special_tokens=True)
        # Retain only the final answer from models with a separate thinking section.
        if "</think>" in answer:
            answer = answer.rsplit("</think>", 1)[1]
        eos_ids = eos if isinstance(eos, list) else [eos]
        stopped = bool(len(tokens) and int(tokens[-1]) in eos_ids)
        return {"answer": answer.strip(), "input_tokens": n, "generated_tokens": len(tokens),
                "at_generation_limit": len(tokens) >= args.max_new_tokens and not stopped,
                "seconds": round(time.perf_counter() - started, 4), "runtime": self.runtime}


def normalize_api_url(value: str) -> str:
    parts = urlsplit(value.strip())
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError("--base-url must be an absolute HTTP(S) API base URL")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("--base-url must not contain credentials, a query, or a fragment")
    path = parts.path.rstrip("/")
    if path.endswith("/chat/completions"):
        path = path[:-len("/chat/completions")]
    if not path:
        path = "/v1"
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def api_settings(args) -> dict:
    base_url = normalize_api_url(args.base_url)
    if not args.model.strip():
        raise ValueError("--model must be a nonempty API model identifier")
    host = urlsplit(base_url).hostname or ""
    profile = args.api_profile
    if profile == "auto":
        profile = "minimax" if host in {"api.minimax.io", "api-us.minimax.io", "api.minimaxi.com"} else "openai"
    if args.max_completion_tokens < 1 or args.api_retries < 0 or not math.isfinite(args.timeout) or args.timeout <= 0:
        raise ValueError("API output limit and timeout must be positive; retries must be nonnegative")
    if args.max_input_chars < 0:
        raise ValueError("--max-input-chars must be nonnegative")
    if args.temperature is not None and (
            not math.isfinite(args.temperature) or not 0 <= args.temperature <= 2):
        raise ValueError("--temperature must be between 0 and 2")
    if args.top_p is not None and (not math.isfinite(args.top_p) or not 0 < args.top_p <= 1):
        raise ValueError("--top-p must be in (0,1]")
    effort = args.reasoning_effort
    if profile == "minimax":
        if args.temperature not in (None, 1.0):
            raise ValueError("MiniMax models use temperature=1. Omit --temperature or set it to 1.")
        if args.top_p not in (None, 0.95):
            raise ValueError("MiniMax models use top_p=0.95. Omit --top-p or set it to 0.95.")
        if effort == "none":
            raise ValueError("MiniMax-M3.1-Flash does not support reasoning_effort=none.")
        effort = effort or "low"
    return {"backend": "openai-compatible-api", "base_url": base_url, "api_profile": profile,
            "model": args.model, "max_completion_tokens": args.max_completion_tokens,
            "token_limit_field": args.token_limit_field,
            "temperature": args.temperature, "top_p": args.top_p,
            "reasoning_effort": effort, "timeout": args.timeout, "api_retries": args.api_retries,
            "max_input_chars": args.max_input_chars}


def resolve_api_key(args) -> str:
    if args.api_key is not None:
        key = args.api_key.strip()
    elif args.api_key_file is not None:
        key = args.api_key_file.expanduser().read_text(encoding="utf-8-sig").strip()
    else:
        key = os.environ.get(args.api_key_env, "").strip()
    if not key or "\n" in key or "\r" in key:
        raise ValueError("Provide one API key with --api-key, --api-key-file, or the environment "
                         f"variable selected by --api-key-env (default MINIMAX_API_KEY).")
    return key


class ApiGenerator:
    """OpenAI-compatible Chat Completions. Does not load local model weights."""

    def __init__(self, args, settings: dict):
        from openai import OpenAI
        self.settings = settings
        self._api_key = resolve_api_key(args)
        # Retries are implemented here so the number of requests is explicit.
        self.client = OpenAI(base_url=settings["base_url"], api_key=self._api_key,
                             timeout=settings["timeout"], max_retries=0)

    def generate(self, system: str, user: str, sample_seed=None) -> dict:
        from openai import APIConnectionError, APIStatusError, APITimeoutError
        settings = self.settings
        if settings["max_input_chars"] and len(system) + len(user) > settings["max_input_chars"]:
            raise ValueError("Input exceeds --max-input-chars. No text was truncated.")
        payload = {"model": settings["model"], "stream": False,
                   "messages": [{"role": "system", "content": system},
                                {"role": "user", "content": user}],
                   settings["token_limit_field"]: settings["max_completion_tokens"]}
        for name in ("temperature", "top_p", "reasoning_effort"):
            if settings[name] is not None:
                payload[name] = settings[name]
        started = time.perf_counter()
        for attempt in range(settings["api_retries"] + 1):
            try:
                response = self.client.chat.completions.create(**payload)
                break
            except (APIConnectionError, APIStatusError, APITimeoutError) as exc:
                status = getattr(exc, "status_code", None)
                transient = isinstance(exc, APIConnectionError) or status in {408, 409, 429} or (
                    status is not None and status >= 500)
                if not transient or attempt == settings["api_retries"]:
                    detail = str(exc).replace(self._api_key, "[REDACTED]")[:400]
                    raise RuntimeError(f"API request failed ({type(exc).__name__}, HTTP {status}): {detail}") from None
                print(f"Temporary API error (HTTP {status}); retry {attempt+1}/{settings['api_retries']}",
                      file=sys.stderr, flush=True)
                time.sleep(min(2 ** attempt, 15))
        extra = getattr(response, "model_extra", None) or {}
        provider_status = extra.get("base_resp")
        if isinstance(provider_status, dict) and provider_status.get("status_code", 0) != 0:
            message = str(provider_status.get("status_msg", "")).replace(self._api_key, "[REDACTED]")[:300]
            raise RuntimeError(f"Provider error {provider_status['status_code']}: {message}")
        if not response.choices:
            raise RuntimeError("API response contains no choices. No prediction was saved.")
        choice = response.choices[0]
        answer = choice.message.content or ""
        if not isinstance(answer, str):
            raise RuntimeError("Expected a text message.content in the API response")
        # Do not read or save reasoning_content. Only the final answer is evaluated.
        usage = response.usage.model_dump(mode="json") if response.usage is not None else {}
        return {"answer": answer.strip(), "input_tokens": usage.get("prompt_tokens"),
                "generated_tokens": usage.get("completion_tokens"),
                "at_generation_limit": choice.finish_reason == "length",
                "finish_reason": choice.finish_reason, "usage": usage,
                "response_model": response.model, "response_id": response.id,
                "received_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "api_attempts": attempt + 1, "seconds": round(time.perf_counter() - started, 4),
                "runtime": {"backend": "api", "base_url": settings["base_url"]}}


def inference_main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("--base-url", "--api-base-url", default=DEFAULT_API_URL,
                        help="OpenAI-compatible API base URL, e.g. https://api.minimax.io or its /v1 URL")
    parser.add_argument("--model", default=DEFAULT_API_MODEL, help="API model identifier")
    credentials = parser.add_mutually_exclusive_group()
    credentials.add_argument("--api-key", help="API key; environment variable or key file is also supported")
    credentials.add_argument("--api-key-file", type=Path, help="UTF-8 file containing the API key")
    credentials.add_argument("--api-key-env", default="MINIMAX_API_KEY", help="Environment variable containing the API key")
    parser.add_argument("--api-profile", choices=["auto", "minimax", "openai"], default="auto",
                        help="Provider parameter defaults; auto identifies official MiniMax hosts")
    parser.add_argument("--max-completion-tokens", "--max-new-tokens", type=int, default=4096,
                        help="Total API completion budget, including reasoning tokens")
    parser.add_argument("--token-limit-field", choices=["max_completion_tokens", "max_tokens"],
                        default="max_completion_tokens", help="Use max_tokens for older compatible APIs")
    parser.add_argument("--reasoning-effort", choices=["none", "low", "medium", "high", "xhigh", "max"],
                        help="MiniMax defaults to low in this script; omitted for generic APIs")
    parser.add_argument("--temperature", type=float, help="Omit to use provider defaults")
    parser.add_argument("--top-p", type=float, help="Omit to use provider defaults")
    parser.add_argument("--timeout", type=float, default=180, help="API request timeout in seconds")
    parser.add_argument("--api-retries", type=int, default=2, help="Retries for transient HTTP/connection errors")
    parser.add_argument("--max-input-chars", type=int, default=0, help="Optional character limit; 0 disables it")
    parser.add_argument("--offline", action="store_true", help="Use a cached/local dataset; generation still needs the API")
    parser.add_argument("--data", help="Local FinAtlas_Bench.parquet; otherwise download the pinned public file")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--limit", type=int, help="Evaluate the first N rows for a smoke test")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--prepare-only", action="store_true", help="Check data and prompt without sending an API request")
    parser.add_argument("--prompt-file", type=Path, default=ROOT / "prompts/macro-extraction.md")
    args = parser.parse_args(argv)
    settings = api_settings(args)
    data = get_data(args.data, args.offline)
    all_rows, data_hash = load_rows(data)
    if args.limit is not None and args.limit < 1:
        raise ValueError("--limit must be positive")
    rows = all_rows[:args.limit] if args.limit is not None else all_rows
    system, user_template = read_prompt(args.prompt_file)
    if "{timestamp}" not in user_template or "{text}" not in user_template:
        raise ValueError("Extraction prompt must contain {timestamp} and {text}")
    if args.prepare_only:
        print(json.dumps({"dataset_rows": len(all_rows), "selected_rows": len(rows),
                          "dataset_sha256": data_hash, "prompt_valid": True,
                          "backend": "api", "base_url": settings["base_url"], "api_called": False,
                          "model_loaded": False, "gpu_tested": False}, indent=2))
        return
    config = {"stage": "inference", "protocol": PROTOCOL, "data_sha256": data_hash,
              "selected_rows": [r["row"] for r in rows], "dataset_rows": len(all_rows),
              "prompt": {"system": system, "user": user_template},
              "backend": "api", "model": settings, "model_files": None, "versions": package_versions()}
    run = start_run(args.output_dir, config, args.resume)
    cache_path = args.output_dir / "predictions.jsonl"
    cached = load_jsonl(cache_path, repair_tail=args.resume)
    expected = {r["id"]: r for r in rows}
    if set(cached) - set(expected):
        raise ValueError("Prediction cache contains unknown sample IDs")
    for key, rec in cached.items():
        if rec.get("input_hash") != expected[key]["input_hash"]:
            raise ValueError(f"Cached input mismatch: {key}")
    generator = None
    for index, row in enumerate(rows, 1):
        if row["id"] in cached:
            continue
        if generator is None:
            generator = ApiGenerator(args, settings)
        user = render(user_template, text=row["text"], timestamp=row["timestamp"])
        response = generator.generate(system, user)
        try:
            events, error = parse_events(response["answer"]), None
        except ValueError as exc:
            events, error = None, str(exc)
        record = {"id": row["id"], "row": row["row"], "input_hash": row["input_hash"],
                  **response, "events": events, "format_error": error}
        append_jsonl(cache_path, record)
        cached[row["id"]] = record
        print(f"[{index}/{len(rows)}] row={row['row']} events={len(events) if events is not None else 'INVALID'}",
              flush=True)
    summary = {"complete": True, "samples": len(rows), "dataset_rows": len(all_rows),
               "scope": "full" if len(rows) == len(all_rows) else "subset",
               "format_failures": sum(r["format_error"] is not None for r in cached.values()),
               "generation_limit_count": sum(r["at_generation_limit"] for r in cached.values()),
               "api_attempts": sum(r.get("api_attempts", 0) for r in cached.values()),
               "known_input_tokens": sum(r.get("input_tokens") or 0 for r in cached.values()),
               "known_completion_tokens": sum(r.get("generated_tokens") or 0 for r in cached.values()),
               "records_without_usage": sum(r.get("input_tokens") is None for r in cached.values()),
               "run_signature": run["signature"]}
    atomic_json(args.output_dir / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    try:
        inference_main()
    except KeyboardInterrupt:
        print("\nPaused. Completed records are saved. Rerun the same command with --resume.", file=sys.stderr)
        sys.exit(130)
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
