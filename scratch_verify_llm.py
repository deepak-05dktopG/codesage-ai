from app.llm import generate_change

context = [{"file": "repos/x.py", "start_line": 1, "end_line": 2, "text": 'def greet(name): return "hello " + name'}]
result = generate_change("make greet handle None", context)
print(result["plan"])
print(result["change"])