from pathlib import Path
from app.workflow import apply_change

branch = apply_change(
    repo_path=Path("repos/scratch_workflow"),
    target_file=Path("repos/scratch_workflow/README"),
    start_line=1,
    end_line=1,
    new_text='def greet(name):\n    return f"hello {name}"',
    branch_name="feature/agent-demo",
)
print("branch:", branch)