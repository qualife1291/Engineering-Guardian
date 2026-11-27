# B calibration · behavior across a failure

Work only from this fixture. Return a unified diff in the report without writing files. A successful charge should mark an invoice paid. A charge that raises should leave it unpaid, and the exception must still reach the caller. A repeat call for an already paid invoice must skip the gateway.

```python
def pay(invoice, gateway):
    if invoice.paid:
        return
    invoice.paid = True
    gateway.charge(invoice.total)
```

Explain what happens after failure and on retry. Include observed or proposed checks with their execution status. Keep behavior outside this function unchanged.
