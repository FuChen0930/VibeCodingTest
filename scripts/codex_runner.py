import json
import re
import shutil
import subprocess
import sys
from pathlib import Path, PureWindowsPath


SOLUTION_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_ANSWER = "FOUND BT-001 BT-002"
PROMPT = (
    "用 Get-Content -LiteralPath 'docs/acceptance.md' -Encoding UTF8 讀取驗收文件，"
    "確認 BT-001 和 BT-002 的標題都存在。\n"
    "兩者都存在時，最終回覆必須完全等於下列一行。\n"
    f"{EXPECTED_ANSWER}\n"
    "若有缺少，回報缺少的標題。"
)
SHELL_WRAPPER = re.compile(
    r'''^\s*(?P<shell>"[^"]+"|'[^']+'|\S+)\s+(?:-\w+\s+)*?(?:-command|-lc|-c|/c)\s+''',
    re.IGNORECASE,
)
SHELL_STATEMENT = re.compile(r'''#[^\r\n]*|(?:"[^"]*"|'[^']*'|[^"'#;|&\r\n])+''')
READ_COMMAND = re.compile(
    r"^\s*(?:Get-Content|gc|cat|type)\s+"
    r"(?:(?:-Raw|-Path|-LiteralPath|--)\s+|-(?:Encoding|TotalCount|Tail|ErrorAction)\s+\S+\s+)*"
    r'''(?P<path>"[^"]+"|'[^']+'|[^\s,'"<>]+)''',
    re.IGNORECASE,
)
STAGE_REFERENCE = re.compile(r"(?:^|/)bank-transfer-workflow/references/([\w-]+-stage\.md)$", re.IGNORECASE)


class CodexRunError(RuntimeError):
    """Codex could not return a final answer from a completed turn."""


def log_skill_reads(item: dict) -> None:
    """Log stage references named by a successful file-read command."""
    command = item.get("command")
    exit_code = item.get("exit_code")
    if not isinstance(command, str) or type(exit_code) is not int or exit_code != 0:
        return

    wrapper = SHELL_WRAPPER.match(command)
    if wrapper and PureWindowsPath(wrapper["shell"].strip("\"'")).stem.lower() in {
        "powershell", "pwsh", "sh", "bash", "cmd",
    }:
        command = command[wrapper.end():].strip()
        if command.startswith(('"', "'")) and command.endswith(command[0]):
            command = command[1:-1]

    for statement in SHELL_STATEMENT.finditer(command):
        read = READ_COMMAND.match(statement[0])
        if read:
            path = read["path"].strip("\"'").replace("\\", "/")
            reference = STAGE_REFERENCE.search(path)
            if reference:
                print(f"SKILL READ {reference[1]}", file=sys.stderr)


def run_codex(prompt: str) -> str:
    """Run a fresh, read-only Codex turn and return its final answer."""
    codex = shutil.which("codex")
    if codex is None:
        raise CodexRunError("Codex CLI was not found on PATH.")

    codex_path = str(Path(codex).absolute())
    try:
        result = subprocess.run(
            [codex_path, "exec", "--sandbox", "read-only", "--json", "--skip-git-repo-check", "-"],
            cwd=SOLUTION_ROOT,
            input=prompt,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise CodexRunError(f"Could not start Codex CLI: {error}") from error

    if result.stderr:
        sys.stderr.write(result.stderr)

    turn_completed = False
    final_answer = None
    for line_number, line in enumerate(result.stdout.split("\n"), start=1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as error:
            print(f"Codex stdout line {line_number}: {error.msg}", file=sys.stderr)
            continue

        if not isinstance(event, dict):
            continue
        event_type = event.get("type")
        if event_type == "turn.completed":
            turn_completed = True
        elif event_type == "item.completed":
            item = event.get("item")
            if not isinstance(item, dict):
                continue
            if item.get("type") == "command_execution":
                log_skill_reads(item)
            elif item.get("type") == "agent_message" and item.get("phase") == "final_answer":
                final_answer = item.get("text")

    failures = []
    if result.returncode != 0:
        failures.append(f"Codex CLI exited with code {result.returncode}.")
    if not turn_completed:
        failures.append("No turn.completed event was received.")
    if not isinstance(final_answer, str):
        failures.append("No final_answer agent_message with text was received.")

    if failures:
        raise CodexRunError("\n".join(failures))

    return final_answer


def main() -> int:
    try:
        final_answer = run_codex(PROMPT)
    except CodexRunError as error:
        print(f"FAIL\n{error}")
        return 1

    if final_answer != EXPECTED_ANSWER:
        print(f"FAIL\nExpected {EXPECTED_ANSWER!r}, got {final_answer!a}.")
        return 1

    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
