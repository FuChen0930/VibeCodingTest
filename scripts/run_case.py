import argparse
import subprocess
import sys
from pathlib import Path

if __package__:
    from .codex_runner import SOLUTION_ROOT
    from .run_spec_stage import read_case
else:
    from codex_runner import SOLUTION_ROOT
    from run_spec_stage import read_case


def run_stage(script_name: str, case_path: Path) -> None:
    script = SOLUTION_ROOT / "scripts" / script_name
    result = subprocess.run(
        [sys.executable, str(script), "--case-file", str(case_path)],
        cwd=SOLUTION_ROOT,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"{script_name} exited with code {result.returncode}.")


def filtered_test_passes(case_id: str, test_name: str) -> bool:
    try:
        result = subprocess.run(
            [
                "dotnet", "test", "BankTransfer.sln", "--no-restore",
                "--filter", f"FullyQualifiedName={test_name}",
                "--", "RunConfiguration.TreatNoTestsAsError=true",
            ],
            cwd=SOLUTION_ROOT,
            check=False,
        )
    except OSError as error:
        reason = f"could not start the filtered test ({error})"
    else:
        if result.returncode == 0:
            return True
        reason = f"filtered test exited with code {result.returncode}"

    print(f"{case_id} {reason}. Running the implementation stage.", flush=True)
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the staged BankTransfer workflow for a case file.")
    parser.add_argument("--case-file", type=Path, required=True, help="Path to a JSON case file.")
    arguments = parser.parse_args(argv)

    case_id = str(arguments.case_file)
    try:
        case_path = arguments.case_file.resolve()
        case = read_case(case_path)
        case_id = case.expected["case_id"]

        run_stage("run_spec_stage.py", case_path)
        if case.artifacts["tests"].is_file() and filtered_test_passes(case_id, case.test_name):
            print(f"{case_id} already GREEN", flush=True)
            run_stage("run_workflow.py", case_path)
        else:
            run_stage("run_implementation_stage.py", case_path)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"CASE FAIL {case_id}\n{error}")
        return 1

    print(f"CASE PASS {case_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
