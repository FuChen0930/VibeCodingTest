import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

if __package__:
    from .codex_runner import SOLUTION_ROOT
    from .quality_gate import case_id, run_quality_gate
    from .run_spec_stage import read_case
else:
    from codex_runner import SOLUTION_ROOT
    from quality_gate import case_id, run_quality_gate
    from run_spec_stage import read_case


ARTIFACTS = {
    "acceptance_spec": "docs/acceptance.md",
    "tests": "tests/BankTransfer.Tests/TransferServiceTests.cs",
    "implementation": "src/BankTransfer.Core/TransferService.cs",
}


def write_state(path: Path, case: str, status: str, exit_code: int | None, artifacts: dict) -> None:
    state = {
        "case_id": case,
        "stage": "quality_gate",
        "status": status,
        "exit_code": exit_code,
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "artifacts": artifacts,
    }
    temporary_file = NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
    )
    temporary_path = Path(temporary_file.name)
    try:
        with temporary_file:
            json.dump(state, temporary_file, indent=2)
            temporary_file.write("\n")
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run and record the BankTransfer workflow.")
    cases = parser.add_mutually_exclusive_group()
    cases.add_argument("--case", type=case_id, default="BT-001", help="case ID (default: BT-001)")
    cases.add_argument("--case-file", type=Path, help="Path to a JSON case file.")
    arguments = parser.parse_args(argv)

    if arguments.case_file is None:
        case = arguments.case
        test_filter = f"FullyQualifiedName~{case.replace('-', '')}"
        artifacts = ARTIFACTS.copy()
        if case == "BT-003":
            artifacts["tests"] = "tests/BankTransfer.Tests/ZeroAmountTransferTests.cs"
    else:
        try:
            case_file = read_case(arguments.case_file)
        except (OSError, ValueError, RuntimeError) as error:
            print(f"Invalid case file {arguments.case_file}: {error}", file=sys.stderr)
            return 1
        case = case_file.expected["case_id"]
        test_filter = f"FullyQualifiedName={case_file.test_name}"
        artifacts = case_file.document["artifacts"]

    state_path = SOLUTION_ROOT / "workflow" / f"{case}.json"
    state_path.parent.mkdir(exist_ok=True)
    write_state(state_path, case, "running", None, artifacts)

    try:
        exit_code = run_quality_gate(test_filter)
    except (OSError, KeyboardInterrupt) as error:
        print(f"Quality gate stopped for {case}: {error or 'interrupted'}", file=sys.stderr)
        exit_code = 1
    status = "passed" if exit_code == 0 else "failed"
    write_state(state_path, case, status, exit_code, artifacts)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
