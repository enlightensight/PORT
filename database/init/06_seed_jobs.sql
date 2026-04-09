-- Align seed jobs with existing seed zones
TRUNCATE TABLE jobs CASCADE;

INSERT INTO jobs (job_id, vehicle_id, container_id, pickup_zone, drop_zone, status, assigned_at, priority) VALUES
('JOB-4810', 'ITV-047', 'MSKU1234567', 'BERTH-B2', 'STACK-A1-1', 'in_progress', NOW() - INTERVAL '15 minutes', 1),
('JOB-4811', 'ITV-023', 'TCLU7654321', 'STACK-A1-1', 'BERTH-B1', 'in_progress', NOW() - INTERVAL '10 minutes', 2),
('JOB-4812', 'ITV-031', 'MSCU9876543', 'BERTH-B1', 'STACK-A1-2', 'assigned', NOW() - INTERVAL '5 minutes', 1),
('JOB-4813', 'ITV-012', 'HLXU1122334', 'STACK-A1-3', 'BERTH-B2', 'in_progress', NOW() - INTERVAL '20 minutes', 1),
('JOB-4814', 'ITV-058', 'CMAU5566778', 'BERTH-B2', 'STACK-A1-1', 'assigned', NOW() - INTERVAL '2 minutes', 3);
