# Spotify Most Streamed Songs

Open `results/index.html` for the six-section handout. The included source CSV is from
the Spotify-Analysis repository at commit `f8bc46d30926e85eaeb329f98d6e5e7d8299b0a8`.

## Rebuild

Use Python 3.10+ and SQLite 3.30+. From the extracted project directory:

```sh
python -m pip install -r requirements.txt
python analyze.py --output results
```

Pass a different CSV of the same schema as the first positional argument if needed.

## Query the database

```sql
SELECT track, artists, streams, stream_rank
FROM stream_leaderboard
ORDER BY stream_rank, track_id LIMIT 10;

SELECT artist, ROUND(split_streams / 1e9, 2) AS split_billions, top100
FROM artist_leaderboard
ORDER BY split_streams DESC LIMIT 10;

SELECT metric, track, value, metric_rank
FROM metric_leaderboard
WHERE metric_rank <= 3
ORDER BY metric, metric_rank, track_id;

SELECT dimension, bucket, n, median, total, median_rank, total_rank
FROM group_leaderboard
ORDER BY dimension, median_rank, bucket;
```

The Python code loads the data and calculates correlations and quantile bands.
The SQL file builds the reusable deduplication and leaderboard views.
Missing values remain missing. Numeric field rankings retain ties. Stream rank
uses competition ranking, with the same stream rank for tied values.

The CSVs contain the song, group and artist leaderboards, platform associations,
strongest platform groups, the numeric rank-correlation matrix and the top 20
song profiles.
