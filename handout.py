"""Render the analysis as a standalone HTML handout."""
from html import escape
import pandas as pd


def label(value):
    return str(value).replace('_', ' ').replace('spotify', 'Spotify').replace(
        'deezer', 'Deezer').replace('apple', 'Apple').replace('shazam', 'Shazam')


def millions(value):
    return f'{value / 1e6:,.0f}M'


def billions(value):
    return f'{value / 1e9:,.2f}B'


def table(frame):
    return '<div class="table">' + frame.to_html(index=False, border=0, na_rep='Missing') + '</div>'


def write_handout(output, raw, tracks, known, platform, audio, tables):
    stats = tables['platform_associations'].sort_values('overall_rho', ascending=False)
    associations = pd.DataFrame({
        'Presence': stats.metric.map(label), 'Songs': stats.n,
        'Overall ρ': stats.overall_rho.map('{:.3f}'.format),
        'Within-year ρ': stats.within_year_rho.map('{:.3f}'.format),
        'Partial rank correlation': stats.partial_rho.map('{:.3f}'.format),
        'High median': stats.high_median.map(millions), 'Low median': stats.low_median.map(millions),
    })
    strongest = tables['strongest_platform'].sort_values('median', ascending=False)
    strongest = pd.DataFrame({'Highest percentile': strongest.strongest.map(label),
                              'Songs': strongest.n, 'Median streams': strongest['median'].map(millions)})
    leaders = tables['song_rankings'].query('metric_rank == 1').copy()
    leaders['Metric'] = leaders.metric.map(label)
    leaders['Value'] = [v if m == 'release_date' else f'{float(v):,.0f}'
                        for m, v in zip(leaders.metric, leaders.value)]
    leaders = leaders.rename(columns={'track': 'Song', 'artists': 'Artist'})
    groups = tables['group_rankings']
    cohort = known.assign(cohort=pd.cut(known.released_year, [0, 2009, 2015, 2020, 2021, 2022, 2023],
        labels=['Through 2009','2010–2015','2016–2020','2021','2022','2023']))
    cohort = cohort.groupby('cohort', observed=True).streams.agg(['size','median','sum']).reset_index()
    cohort = pd.DataFrame({'Release cohort': cohort.cohort, 'Songs': cohort['size'],
                           'Median streams': cohort['median'].map(millions), 'Total': cohort['sum'].map(billions)})
    selected = tables['artist_rankings'].head(10)
    artists = pd.DataFrame({'Artist': selected.artist, 'Songs': selected.tracks,
                            'Split credit': selected.split_streams.map(billions),
                            'Full credit': selected.full_streams.map(billions), 'Top 20': selected.top20,
                            'Top 100': selected.top100, 'Best rank': selected.best_rank})
    profiles = tables['song_profiles'].head(10)
    first = profiles.iloc[0]
    songs = pd.DataFrame({'Rank': profiles.stream_rank, 'Song': profiles.track, 'Artist': profiles.artists,
                          'Release': profiles.release_date, 'Streams': profiles.streams.map(billions),
                          'BPM': profiles.bpm, 'Energy %': profiles.energy,
                          'Acousticness %': profiles.acousticness, 'Danceability %': profiles.danceability})
    pairs = tables['metric_correlations'].set_index('metric')
    chart = ''.join(f'<div class="bar"><span>{escape(label(row.metric))}</span>'
                    f'<div><i style="width:{100 * row.overall_rho:.1f}%"></i></div>'
                    f'<strong>{row.overall_rho:.3f}</strong></div>' for row in stats.itertuples())
    audio_stats = pd.DataFrame({'Feature': list(map(label, audio)),
                                'All songs median': [known[c].median() for c in audio],
                                'Top 20 median': [tables['song_profiles'][c].median() for c in audio],
                                'Stream ρ': [f'{pairs.loc[c,"streams"]:.3f}' for c in audio]})
    files = ''.join(f'<li><a href="{name}.csv">{escape(label(name))} (CSV)</a></li>' for name in tables)
    group_summary = groups[groups.dimension.isin(['artist_count', 'mode'])].copy()
    group_summary['Median streams'] = group_summary['median'].map(millions)
    group_summary = group_summary.rename(columns={'dimension':'Group', 'bucket':'Value', 'n':'Songs'})
    html = f'''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Spotify Most Streamed Songs</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f6f2;color:#13251d;font:16px/1.55 system-ui,sans-serif}}
main{{max-width:1060px;margin:auto;padding:36px 24px 64px}}header{{background:#123b2c;color:white;border-radius:18px;padding:28px}}
h1{{font-size:clamp(2rem,5vw,3rem);line-height:1.1;margin:.2em 0}} h2{{margin-top:2em}} h3{{margin-bottom:.4em}}
a{{color:#08663e}} header a{{color:#d0ffe2}} .table{{overflow:auto}}table{{border-collapse:collapse;width:100%;background:white;font-size:.89rem;text-align:left}}
th,td{{padding:8px 10px;border-bottom:1px solid #dbe5dd}}th{{background:#e2eee6;text-align:left}}
.bar{{display:grid;grid-template-columns:156px 1fr 55px;gap:10px;align-items:center;margin:7px 0}}
.bar div{{background:#dbe5dd;border-radius:5px}}.bar i{{display:block;background:#18804d;border-radius:5px;height:14px}}
@media print{{body{{background:white}}main{{padding:0}}table{{font-size:9pt}}section{{break-inside:auto}}tr{{break-inside:avoid}}}}
</style><main>
<header><p>Python + SQLite analysis handout</p><h1>Spotify Most Streamed Songs</h1>
<p>Spotify playlist presence had the strongest relationship with cumulative Spotify streams.
{escape(str(first.track))} led with {billions(first.streams)} streams.</p>
<p><a href="spotify-analysis.zip" download>Download the complete project and results</a></p></header>
<section><h2>1. Dataset and method</h2>
<p>{len(raw):,} source rows, {len(tracks):,} track and artist combinations, and {len(known):,} valid stream totals.
The valid tracks total {billions(known.streams.sum())} streams with a median of {millions(known.streams.median())}.
The top ten account for {profiles.streams.sum()/known.streams.sum():.2%} of the total.</p>
<p>Python parses numeric counts and dates, expands artist credits, builds group bands, and computes rank correlations.
SQLite deduplicates trimmed title and artist credits, retaining the row with the highest valid stream count and using source order for ties.
SQLite ranks tracks, groups, and artists. Invalid stream counts and missing platform counts are preserved as missing.
The cleaned dataset has {tracks.shazam_charts.isna().sum()} missing Shazam counts and {tracks.key.isna().sum()} missing keys.</p>
<p><a href="https://github.com/qin584715-ai/Spotify-Analysis/commit/f8bc46d30926e85eaeb329f98d6e5e7d8299b0a8">Source CSV revision</a></p></section>
<section><h2>2. Platform presence and streams</h2>
<p>Spearman rank correlation between each platform count and Spotify streams.</p>
{chart}{table(associations)}
<p>High and low presence use the inclusive upper and lower quartile cutoffs, so tied zero counts can make the low group larger.
Within-year correlation uses centered percentile ranks within each release year.
Partial rank correlation controls for release-year rank and the six other platform measures among complete cases.
The largest correlation change when retaining repeats is {(stats.overall_rho-stats.raw_rho).abs().max():.4f}.</p>
<p>Spotify and Deezer playlist counts had a correlation of {pairs.loc["spotify_playlists","deezer_playlists"]:.3f}.
In 2022, Spotify chart correlation was {known[known.released_year.eq(2022)].streams.corr(known[known.released_year.eq(2022)].spotify_charts, method="spearman"):.3f}, slightly above the corresponding playlist correlation of {known[known.released_year.eq(2022)].streams.corr(known[known.released_year.eq(2022)].spotify_playlists, method="spearman"):.3f}.</p>
<h3>Strongest measure per song</h3>
<p>The group is determined by the highest platform percentile among songs with all seven measures. Tied leaders are excluded.</p>
{table(strongest)}</section>
<section><h2>3. Release dates, collaboration, and sound</h2>
<p>Release year and stream rank had a correlation of {pairs.loc["released_year","streams"]:.3f}.
The more recent cohorts have lower per-song medians, with less elapsed time to accrue streams and different sample composition.</p>
{table(cohort)}
<h3>Artist count and musical mode</h3>{table(group_summary[['Group','Value','Songs','Median streams']])}
<h3>Audio features</h3>
<p>Individual audio features were weakly associated with streams. Energy and acousticness were more strongly associated with each other ({pairs.loc["energy","acousticness"]:.3f}).</p>
{table(audio_stats)}</section>
<section><h2>4. Which artists dominate?</h2>
<p>Split credit divides each track’s streams equally among the listed artists. Full credit gives the whole track total to each listed artist.
Artist rows below are sorted by split-credit streams.</p>{table(artists)}</section>
<section><h2>5. Prominent songs and metric leaders</h2>
<p>“Blinding Lights” paired 171 BPM and 80% energy with the highest Apple playlist count. “Shape of You” combined 83% danceability and 6,808 Deezer playlist appearances. “Someone You Loved” reached third with 75% acousticness and 41% energy.</p>
{table(songs)}
<h3>First place across all ranked fields</h3>
<p>The table retains ties. Release-date rank starts with the latest date. Audio percentages rank by feature value.</p>
{table(leaders[['Metric','Song','Artist','Value']])}</section>
<section><h2>6. Interpretation and limitations</h2>
<p>This selected snapshot records cumulative Spotify streams and platform presence counts. The source does not track the timing, reach,
or duration of placements. The results describe associations within the sample. They cannot establish whether placement drove streams or popularity led to placement.
Repeated titles may represent multiple releases or versions. Artist attribution uses the names recorded in the CSV.</p>
<h3>Results and reproducibility</h3><ul>{files}<li><a href="spotify.sqlite" download>SQLite database</a></li>
<li><a href="spotify-analysis.zip" download>Project ZIP with Python, SQL, source CSV and generated results</a></li></ul></section>
</main></html>'''
    (output / 'index.html').write_text(html, encoding='utf-8')
