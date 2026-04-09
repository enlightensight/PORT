from datetime import datetime, timezone

from app.services.tos_adapter import normalize_job_record, parse_csv_jobs


def test_normalize_job_record_with_aliases():
    record = {
        "jobNo": "JOB-123",
        "truck_id": "ITV-047",
        "containerNo": "MSKU1234567",
        "origin_zone": "BERTH-B2",
        "dest_zone": "YARD-C4",
        "state": "in progress",
        "assignment_time": "2026-04-03T10:15:00Z",
        "priority_level": "2",
    }

    job = normalize_job_record(record, source="api")

    assert job.job_id == "JOB-123"
    assert job.vehicle_id == "ITV-047"
    assert job.container_id == "MSKU1234567"
    assert job.pickup_zone == "BERTH-B2"
    assert job.drop_zone == "YARD-C4"
    assert job.status == "in_progress"
    assert job.priority == 2
    assert job.assigned_at == datetime(2026, 4, 3, 10, 15, 0, tzinfo=timezone.utc)


def test_parse_csv_jobs_normalizes_status_and_priority():
    content = (
        "job_id,vehicle_id,container_id,pickup_zone,drop_zone,status,assigned_at,priority\n"
        "J-1,ITV-001,CONT-001,YARD-A1,BERTH-B1,open,2026-04-03T12:00:00Z,3\n"
        "J-2,ITV-002,CONT-002,YARD-A2,BERTH-B2,done,2026-04-03T12:02:00Z,\n"
    ).encode("utf-8")

    jobs = parse_csv_jobs(content)

    assert len(jobs) == 2
    assert jobs[0].status == "assigned"
    assert jobs[0].priority == 3
    assert jobs[1].status == "completed"
    assert jobs[1].priority == 1
