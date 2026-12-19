import argparse
import json
import stat
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.etree.ElementTree import ParseError

if __package__:
    from .codex_runner import SOLUTION_ROOT, CodexRunError, run_codex
    from .run_spec_stage import CaseFile, read_case, unique_object
    from .run_test_stage import verify_red
else:
    from codex_runner import SOLUTION_ROOT, CodexRunError, run_codex
    from run_spec_stage import CaseFile, read_case, unique_object
    from run_test_stage import verify_red


CASE_ID = "BT-003"
TRANSFER_PATH = SOLUTION_ROOT / "src" / "BankTransfer.Core" / "TransferService.cs"
PROMPT = (
    "請讀取 docs/acceptance.md 的 BT-003、tests/BankTransfer.Tests/ZeroAmountTransferTests.cs、"
    "src/BankTransfer.Core/TransferService.cs，以及 workflow/BT-003-red.trx。\n"
    "依據規格與 RED 證據產生 TransferService.cs 的完整候選實作。"
    "amount == 0m 時回傳 (false, fromBalance, toBalance)，"
    "保留既有的成功轉帳及餘額不足行為，以及原有的公開 API。\n"
    "最終只回覆一個純 JSON 物件。case_id 為 BT-003，source 為完整 C# 原始碼字串。"
    "省略 Markdown 圍欄及說明。"
)


class StageError(RuntimeError):
    """An implementation stage check prevented GREEN confirmation."""


def run_script(script_name: str, *arguments: str) -> int:
    script = SOLUTION_ROOT / "scripts" / script_name
    result = subprocess.run(
        [sys.executable, str(script), *arguments], cwd=SOLUTION_ROOT, check=False
    )
    return result.returncode


def case_prompt(case: CaseFile, red_report: Path) -> str:
    context = json.dumps({
        "case": case.document,
        "red_evidence": red_report.relative_to(SOLUTION_ROOT).as_posix(),
    }, ensure_ascii=False, indent=2)
    return (
        "請使用 $bank-transfer-workflow。當前階段為實作階段。\n"
        "依照 .agents/skills/bank-transfer-workflow/SKILL.md 的 SOP，只讀取對應的階段參考檔，"
        "並依其指引處理下方案例資料。\n"
        f"{context}"
    )


def candidate_source(answer: str, case_id: str = CASE_ID) -> bytes:
    try:
        candidate = json.loads(answer, object_pairs_hook=unique_object)
    except json.JSONDecodeError as error:
        raise ValueError(f"Implementation Agent returned invalid JSON ({error}).") from error

    if not isinstance(candidate, dict):
        raise ValueError("Implementation Agent must return a JSON object.")
    if candidate.get("case_id") != case_id:
        raise ValueError(f"Expected case_id {case_id}, got {candidate.get('case_id')!r}.")
    source = candidate.get("source")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Implementation Agent source must be a non-empty string.")
    return source.encode("utf-8")


def replace_source(implementation_path: Path, contents: bytes, mode: int) -> None:
    stream = NamedTemporaryFile(mode="wb", dir=implementation_path.parent, delete=False)
    temporary_path = Path(stream.name)
    try:
        with stream:
            stream.write(contents)
        temporary_path.chmod(mode)
        temporary_path.replace(implementation_path)
    finally:
        temporary_path.unlink(missing_ok=True)


def verify_candidate(
    implementation_path: Path, original: bytes, candidate: bytes, workflow_args: tuple[str, ...]
) -> None:
    if implementation_path.read_bytes() != original:
        raise StageError(f"{implementation_path.name} changed while Codex prepared the candidate.")
    mode = stat.S_IMODE(implementation_path.stat().st_mode)

    try:
        replace_source(implementation_path, candidate, mode)
        gate_exit = run_script("run_workflow.py", *workflow_args)
        if gate_exit != 0:
            raise StageError(f"run_workflow.py {' '.join(workflow_args)} exited with code {gate_exit}.")
    except BaseException as error:
        try:
            needs_restore = not implementation_path.is_file() or implementation_path.read_bytes() != original
            if needs_restore:
                replace_source(implementation_path, original, mode)
        except OSError as restore_error:
            raise StageError(f"{error}\nCould not restore {implementation_path.name}: {restore_error}") from restore_error
        if needs_restore:
            print(f"Restored the original {implementation_path.name}.", file=sys.stderr)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the implementation stage and verify GREEN.")
    parser.add_argument("--case-file", type=Path, help="Path to a JSON case file.")
    arguments = parser.parse_args(argv)

    case_id = CASE_ID if arguments.case_file is None else str(arguments.case_file)
    try:
        case = None
        red_args = ()
        workflow_args = ("--case", CASE_ID)
        implementation_path = TRANSFER_PATH
        prompt = PROMPT
        if arguments.case_file is not None:
            case_path = arguments.case_file.resolve()
            case = read_case(case_path)
            case_id = case.expected["case_id"]
            implementation_path = case.artifacts["implementation"]
            red_args = workflow_args = ("--case-file", str(case_path))

        red_exit = run_script("run_test_stage.py", *red_args)
        if red_exit != 0:
            raise StageError(f"run_test_stage.py exited with code {red_exit}. RED was not confirmed.")

        if case is not None:
            red_report = SOLUTION_ROOT / "workflow" / f"{case_id}-red.trx"
            verify_red(red_report, case.test_name)
            prompt = case_prompt(case, red_report)
        original = implementation_path.read_bytes()
        candidate = candidate_source(run_codex(prompt), case_id)
        verify_candidate(implementation_path, original, candidate, workflow_args)
    except KeyboardInterrupt:
        print(f"GREEN NOT CONFIRMED {case_id}\nImplementation stage interrupted.")
        return 1
    except (StageError, CodexRunError, OSError, ValueError, ParseError) as error:
        print(f"GREEN NOT CONFIRMED {case_id}\n{error}")
        return 1

    print(f"GREEN CONFIRMED {case_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
