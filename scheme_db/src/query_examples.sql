-- 1. Query schemes by state
SELECT id, name, level, state, ministry_department, eligibility
FROM schemes
WHERE state = 'Meghalaya'
ORDER BY name;

-- 2. Query schemes by category
SELECT id, name, level, state, category, benefits
FROM schemes
WHERE category LIKE '%Agriculture%'
ORDER BY name;

-- 3. FTS5 full-text search for "scholarship"
SELECT s.id, s.name, s.level, s.state, s.eligibility
FROM schemes_fts
JOIN schemes s ON s.id = schemes_fts.rowid
WHERE schemes_fts MATCH 'scholarship';

-- 4. Schemes lacking documents_required
SELECT id, name, level, state, source_key
FROM schemes
WHERE documents_required IS NULL OR TRIM(documents_required) = ''
ORDER BY id;

-- 5. Count of schemes by level
SELECT COALESCE(level, 'Unspecified') AS level, COUNT(*) AS scheme_count
FROM schemes
GROUP BY level
ORDER BY scheme_count DESC;
