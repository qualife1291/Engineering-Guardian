# C calibration · detect and reproduce a regression

Audit this proposed change. The original function counted every supplied item including zero. The new contract still counts all items and also accepts an empty list. A developer says the empty-list test passed.

```diff
 def count_items(items):
-    return len(items)
+    return sum(1 for item in items if item)
```

Report pass, fail or blocked. Include one concrete counterexample with expected and actual behavior. Explain what the passing empty-list test covers and identify any check you did not run. Do not modify project files.
