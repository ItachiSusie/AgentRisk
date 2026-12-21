"""Each operation produces a contiguous request and outcome."""
def validate_pairs(events):
    if len(events) % 2:
        raise ValueError("missing outcome")
    for i in range(0, len(events), 2):
        req, out = events[i:i+2]
        exclude = {'event_id','seq','result'}
        if (req.result != 'requested' or out.result == 'requested'
                or req.model_dump(exclude=exclude) != out.model_dump(exclude=exclude)):
            raise ValueError(f"events[{i}]: request/outcome mismatch")
