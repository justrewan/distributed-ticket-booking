-- add insertions for your sample data here
-- Sample users
INSERT INTO users (user_id, full_name, email) VALUES
    ('11111111-1111-1111-1111-111111111111', 'Test User One', 'user1@example.com'),
    ('22222222-2222-2222-2222-222222222222', 'Test User Two', 'user2@example.com')
ON CONFLICT DO NOTHING;

-- Sample event
INSERT INTO events (event_id, title, event_date, venue) VALUES
    ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 'Demo Concert', '2027-01-15 20:00:00+02:00', 'Alexandria Hall')
ON CONFLICT DO NOTHING;

-- 10 seats: A1 to A10
INSERT INTO seats (event_id, seat_number)
SELECT 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 'A' || n::STRING
FROM generate_series(1, 10) AS g(n)
ON CONFLICT DO NOTHING;
