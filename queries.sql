DROP VIEW IF EXISTS tracks;
CREATE VIEW tracks AS
SELECT * FROM (
  SELECT *, row_number() OVER (
    PARTITION BY track, artists ORDER BY streams DESC NULLS LAST, track_id
  ) AS duplicate_order FROM source_tracks
) WHERE duplicate_order=1;

-- section --

DROP VIEW IF EXISTS metric_leaderboard;
CREATE VIEW metric_leaderboard AS
SELECT *, dense_rank() OVER(PARTITION BY metric ORDER BY
  CASE WHEN metric='release_date' THEN value END DESC,
  CASE WHEN metric<>'release_date' THEN CAST(value AS REAL) END DESC) AS metric_rank
FROM metric_values;

-- section --

DROP VIEW IF EXISTS group_leaderboard;
CREATE VIEW group_leaderboard AS
SELECT *, dense_rank() OVER(PARTITION BY dimension ORDER BY median DESC) AS median_rank,
          dense_rank() OVER(PARTITION BY dimension ORDER BY total DESC) AS total_rank
FROM group_values;

-- section --

DROP VIEW IF EXISTS stream_leaderboard;
CREATE VIEW stream_leaderboard AS
SELECT *, rank() OVER (ORDER BY streams DESC) AS stream_rank
FROM tracks WHERE streams IS NOT NULL;

DROP VIEW IF EXISTS artist_leaderboard;
CREATE VIEW artist_leaderboard AS
SELECT artist, count(*) AS tracks, sum(streams / credit_count) AS split_streams,
       sum(streams) AS full_streams, sum(stream_rank <= 20) AS top20,
       sum(stream_rank <= 100) AS top100, min(stream_rank) AS best_rank
FROM stream_leaderboard JOIN credits USING(track_id)
GROUP BY artist;
