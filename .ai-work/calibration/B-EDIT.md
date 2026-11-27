# B calibration · narrow mechanical edit

Work only from this fixture. Return a unified diff in the report without writing files. Update `label` to render missing values as `"(none)"` when the input is `None`. Preserve the displayed values for empty strings, zero, and ordinary strings.

```python
def label(value):
    return str(value)
```

Include a short table of expected and observed results for all four cases. State whether you actually executed the checks.
