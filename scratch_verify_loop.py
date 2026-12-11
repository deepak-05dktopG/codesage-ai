import logging
logging.basicConfig(level=logging.INFO)

from app.workflow import run_task

result = run_task("https://github.com/octocat/Hello-World.git", "scratch_workflow", "demo task: replace readme")
print("RESULT:", result)