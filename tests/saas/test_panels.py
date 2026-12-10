from __future__ import annotations

from scripts.saas78_panels import records_table


def test_records_table_preserves_experiment_numbering():
    records = [
        {"name": "lab78-after-06", "id": "id-6", "created_at": "timestamp-6"},
        {"name": "lab78-after-07", "id": "id-7", "created_at": "timestamp-7"},
    ]
    document = records_table(records, start=6)
    assert "<td>6</td><td>lab78-after-06</td>" in document
    assert "<td>7</td><td>lab78-after-07</td>" in document
    assert "<td>1</td>" not in document
    assert "<td>2</td>" not in document
