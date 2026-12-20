"""Step 0 of handoff 29 ($0, no model): what Claude Code's own Grep / Glob / Read hand the model when part of the
searched folder cannot be read. A canned Messages API (in this process, no key, no spend) sends fixed tool calls, one
per turn, to Claude Code headless (`claude -p`, Grep Glob Read only, no user settings) on a made-up temp folder:

    docs/open.md     holds the word ZEBRAFINCH (readable)
    locked/notes.md  holds the word ZEBRAFINCH too, and OSPREYONLY (in no other file); locked/ is chmod 000

Each tool result is printed whole, with its is_error flag, exactly as the CLI sent it to the "model". The real blocked
folder (~/.Trash, macOS privacy) is searched last; for it only codes and counts are printed, never its text.

    python3 scripts/dev/grep_silent_check.py <path to claude>

Known hit (must pass, else the run fails): Grep for the word in docs/ shows the docs line.
Close clean (must pass): Grep for a word in no file, in docs/ only, returns "No matches found" (a true 0).
The finding lines (not pass/fail): what the locked folder and the Trash return."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

WORD, ABSENT, ONLY_LOCKED = "ZEBRAFINCH", "QQXNOWORDQQ", "OSPREYONLY"
TRASH = str(Path.home() / ".Trash")
CALLS = [  # (tool, input, private): private = print codes and counts only
    ("Grep", {"pattern": WORD, "path": "docs", "output_mode": "content", "-n": True}, False),    # 0 known hit
    ("Grep", {"pattern": ABSENT, "path": "docs", "output_mode": "content", "-n": True}, False),  # 1 close clean
    ("Grep", {"pattern": WORD, "path": "locked", "output_mode": "content", "-n": True}, False),  # 2 locked only
    ("Grep", {"pattern": WORD, "path": ".", "output_mode": "content", "-n": True}, False),       # 3 whole, word there
    ("Grep", {"pattern": ABSENT, "path": ".", "output_mode": "content", "-n": True}, False),     # 4 whole, word absent
    ("Grep", {"pattern": WORD, "path": "locked", "output_mode": "files_with_matches"}, False),   # 5 default mode
    ("Glob", {"pattern": "locked/**/*.md"}, False),                                              # 6 list locked
    ("Read", {"file_path": "locked/notes.md"}, False),                                           # 7 read by name
    ("Grep", {"pattern": ABSENT, "path": TRASH, "output_mode": "count"}, True),                  # 8 real blocked
    ("Grep", {"pattern": ONLY_LOCKED, "path": ".", "output_mode": "content", "-n": True}, False), # 9 only in locked
    ("Glob", {"pattern": "**/*"}, False),                                                         # 10 whole, all
    ("Glob", {"pattern": "*"}, False),                                                            # 11 top level
    ("Glob", {"pattern": "**/*.md", "path": "."}, False),                                        # 12 whole, .md
]
KNOWN_HIT, CLEAN = 0, 1


def sse(name: str, data: dict) -> bytes:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n".encode()


class Handler(BaseHTTPRequestHandler):
    results: dict = {}  # tool_use_id -> the tool_result block the CLI sent back
    work = ""

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
        if "count_tokens" in self.path:
            return self.reply({"input_tokens": 10})
        seen = [b for m in body.get("messages", []) if isinstance(m.get("content"), list)
                for b in m["content"] if b.get("type") == "tool_result"]
        for b in seen:
            Handler.results[b["tool_use_id"]] = b
        main = "Grep" in [t.get("name") for t in body.get("tools", [])]
        if main and len(seen) < len(CALLS):
            n = len(seen)
            tool, args, _ = CALLS[n]
            if tool == "Read":
                args = {"file_path": str(Path(Handler.work) / args["file_path"])}
            block, stop = {"type": "tool_use", "id": f"toolu_check{n}", "name": tool, "input": {}}, "tool_use"
            delta = {"type": "input_json_delta", "partial_json": json.dumps(args)}
            whole = dict(block, input=args)
        else:
            text = "done" if main else "ok"
            block, stop = {"type": "text", "text": ""}, "end_turn"
            delta, whole = {"type": "text_delta", "text": text}, {"type": "text", "text": text}
        msg = {"id": "msg_canned", "type": "message", "role": "assistant", "model": body.get("model", "canned"),
               "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}
        if not body.get("stream"):
            return self.reply(dict(msg, content=[whole], stop_reason=stop))
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        self.wfile.write(sse("message_start", {"type": "message_start", "message": msg})
                         + sse("content_block_start", {"type": "content_block_start", "index": 0, "content_block": block})
                         + sse("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": delta})
                         + sse("content_block_stop", {"type": "content_block_stop", "index": 0})
                         + sse("message_delta", {"type": "message_delta", "usage": {"output_tokens": 5},
                                                 "delta": {"stop_reason": stop, "stop_sequence": None}})
                         + sse("message_stop", {"type": "message_stop"}))

    def reply(self, obj: dict) -> None:
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def text_of(block: dict) -> str:
    c = block.get("content")
    return c if isinstance(c, str) else "".join(p.get("text", "") for p in c or [])


def codes(text: str) -> str:
    """Codes and counts only, for a private result."""
    low = text.lower()
    return (f"chars={len(text)} | lines={len(text.splitlines())} | equals 'No matches found'="
            f"{text.strip() == 'No matches found'} | 'not permitted'={low.count('not permitted')} | "
            f"'permission denied'={low.count('permission denied')} | 'rg:'={low.count('rg:')} | "
            f"'error'={low.count('error')}")


def main(claude: str) -> int:
    work = Path(tempfile.mkdtemp(prefix="grep-silent-"))
    (work / "docs").mkdir()
    (work / "locked").mkdir()
    (work / "docs" / "open.md").write_text(f"# Open notes\n\nThe {WORD} line in the open folder.\n")
    (work / "locked" / "notes.md").write_text(f"# Locked notes\n\nThe {WORD} line in the locked folder.\n{ONLY_LOCKED} is here only.\n")
    os.chmod(work / "locked", 0)
    Handler.work = str(work)
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE_CODE_OAUTH"))}
    env.update(ANTHROPIC_BASE_URL=f"http://127.0.0.1:{server.server_address[1]}", ANTHROPIC_API_KEY="dummy-no-spend")
    version = subprocess.run([claude, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"SETUP version={version} | workdir=<temp>/grep-silent-* | locked mode=000 | user={os.getuid() != 0 and 'not root'}")
    trash = subprocess.run(["ls", TRASH], capture_output=True, text=True)
    print(f"TRASH ls from this process | exit={trash.returncode} | stderr {codes(trash.stderr)}")
    try:
        cli = subprocess.run([claude, "-p", "run the checks", "--tools", "Grep,Glob,Read",
                              "--allowedTools", "Grep,Glob,Read", "--add-dir", TRASH,
                              "--setting-sources", "", "--output-format", "text"],
                             cwd=work, env=env, capture_output=True, text=True, timeout=300)
        print(f"CLI exit={cli.returncode} | stdout={cli.stdout.strip()!r} | stderr chars={len(cli.stderr)}")
    finally:
        server.shutdown()
        os.chmod(work / "locked", 0o700)
        shutil.rmtree(work)
    got = {}
    for n, (tool, args, private) in enumerate(CALLS):
        shown = "<~/.Trash>" if private else (args.get("path") or args.get("file_path") or "")
        print(f"CALL {n} | {tool} | pattern={args.get('pattern', '-')!r} | path={shown} | mode={args.get('output_mode', '-')}")
        b = Handler.results.get(f"toolu_check{n}")
        if b is None:
            print(f"RESULT {n} | none: no tool result came back")
            continue
        got[n] = b
        if private:
            print(f"RESULT {n} | is_error={b.get('is_error', False)} | {codes(text_of(b))}")
        else:
            print(f"RESULT {n} | is_error={b.get('is_error', False)} | text={text_of(b)!r}")
    hit = KNOWN_HIT in got and WORD in text_of(got[KNOWN_HIT]) and not got[KNOWN_HIT].get("is_error")
    clean = CLEAN in got and text_of(got[CLEAN]).strip() == "No matches found" and not got[CLEAN].get("is_error")
    print(f"HIT {'pass' if hit else 'FAIL'} | known hit: Grep for the word in docs/ must show its line")
    print(f"CLEAN {'pass' if clean else 'FAIL'} | close clean: a word in no file, docs/ only, must be 'No matches found'")
    print(f"DONE {len(got)} of {len(CALLS)} results | checks {'passed' if hit and clean else 'FAILED'}")
    return 0 if hit and clean else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
