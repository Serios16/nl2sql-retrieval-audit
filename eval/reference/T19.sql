SELECT count(*) AS field_team FROM field_representative
WHERE representative_code NOT LIKE '%\_OPEN' ESCAPE '\'
